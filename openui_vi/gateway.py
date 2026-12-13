"""Zero-dependency async OpenUI Gateway SSE client using `curl -N` + tool-calling loop."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from typing import Any, Callable

from .config import AppConfig
from .tools.router import TOOL_DECLARATIONS, execute_tool


def format_gateway_error(err_obj: Any, http_status: int | None = None) -> str:
    if not isinstance(err_obj, dict):
        return f"Gateway error (HTTP {http_status})" if http_status else "Gateway error"
    msg = str(err_obj.get("message") or "Unknown error")
    etype = str(err_obj.get("type") or "")
    hint = ""
    if etype == "limit_exceeded":
        hint = "\nSee https://console.thesys.dev/limits (or Plans / Credits)."
    elif etype == "promotion_blocked":
        hint = "\nFree-model allowance reached; wait for reset or check https://console.thesys.dev/byok."
    elif etype in ("insufficient_balance", "org_blocked", "org_inactive", "enrollment_incomplete"):
        hint = "\nCheck billing/credits at https://console.thesys.dev/credits."
    elif etype in ("invalid_api_key", "authentication_error", "permission_error") or http_status in (401, 403):
        hint = "\nRun `npx @openuidev/cli@latest generate-api-key` or check https://console.thesys.dev/keys."
    elif etype.startswith("byok_"):
        hint = "\nCheck your provider key at https://console.thesys.dev/byok."
    label = etype if etype else f"HTTP {http_status or '?'}"
    return f"[{label}] {msg}{hint}"


async def stream_gateway_with_tools(
    config: AppConfig,
    messages: list[dict[str, Any]],
    on_delta: Callable[[str], None],
    on_status: Callable[[str], None],
    on_done: Callable[[str], None],
    on_error: Callable[[str], None],
) -> None:
    """Run Gateway Chat Completions SSE via curl -N with multi-round local tool execution."""
    api_key = config.get_api_key()
    if not api_key:
        src = config.get_api_key_source()
        on_error(
            f"API key not found (source: {src}).\n"
            "Run `viframe --setup` or export THESYS_API_KEY / OPENUI_API_KEY.\n"
            "Or launch offline simulator: openui-vi --demo"
        )
        return

    url = config.base_url.rstrip("/") + "/chat/completions"

    for _round in range(config.max_tool_rounds):
        on_status("thinking")
        payload = {
            "model": config.model,
            "messages": messages,
            "tools": TOOL_DECLARATIONS,
            "tool_choice": "auto",
            "stream": True,
        }

        tmp_path: str | None = None
        cfg_path: str | None = None
        proc: asyncio.subprocess.Process | None = None
        content_chunks: list[str] = []
        raw_non_sse: list[str] = []
        tool_calls_map: dict[int, dict[str, Any]] = {}
        finish_reason: str | None = None
        sse_error: str | None = None

        try:
            with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as tf:
                json.dump(payload, tf, ensure_ascii=False)
                tmp_path = tf.name
            with tempfile.NamedTemporaryFile("w", suffix=".curl", encoding="utf-8", delete=False) as cf:
                os.chmod(cf.name, 0o600)
                cf.write(f'header = "Authorization: Bearer {api_key}"\n')
                cfg_path = cf.name

            proc = await asyncio.create_subprocess_exec(
                "curl",
                "-sS",
                "-N",
                "--no-buffer",
                "--proto",
                "=http,https",
                "--proto-redir",
                "=http,https",
                "--max-redirs",
                "5",
                "--connect-timeout",
                "15",
                "-m",
                "90",
                "-K",
                cfg_path,
                "-X",
                "POST",
                url,
                "-H",
                "Content-Type: application/json",
                "-H",
                "Accept: text/event-stream",
                "--data-binary",
                f"@{tmp_path}",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            assert proc.stdout is not None
            while True:
                raw_bytes = await proc.stdout.readline()
                if not raw_bytes:
                    break
                line = raw_bytes.decode("utf-8", errors="replace").strip()
                if not line or line.startswith(":"):
                    continue
                if not line.startswith("data:"):
                    raw_non_sse.append(line)
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    pkt = json.loads(data_str)
                except json.JSONDecodeError:
                    continue

                if isinstance(pkt, dict) and pkt.get("error"):
                    err = pkt["error"]
                    sse_error = format_gateway_error(err, err.get("code") if isinstance(err, dict) else None)
                    break

                choices = pkt.get("choices") or []
                if not choices:
                    continue
                choice = choices[0]
                if choice.get("finish_reason"):
                    finish_reason = choice["finish_reason"]
                delta = choice.get("delta") or {}

                text_delta = delta.get("content")
                if isinstance(text_delta, str) and text_delta:
                    if not content_chunks:
                        on_status("rendering")
                    content_chunks.append(text_delta)
                    on_delta(text_delta)

                for tc in delta.get("tool_calls") or []:
                    idx = int(tc.get("index", 0))
                    entry = tool_calls_map.setdefault(
                        idx,
                        {"id": tc.get("id") or f"call_{idx}", "type": "function", "function": {"name": "", "arguments": ""}},
                    )
                    if tc.get("id"):
                        entry["id"] = tc["id"]
                    fn = tc.get("function") or {}
                    if fn.get("name"):
                        entry["function"]["name"] += fn["name"]
                    if fn.get("arguments"):
                        entry["function"]["arguments"] += fn["arguments"]

            stderr_bytes = await (proc.stderr.read() if proc.stderr else asyncio.sleep(0, result=b""))
            rc = await proc.wait()

        except asyncio.CancelledError:
            if proc and proc.returncode is None:
                proc.kill()
            raise
        except Exception as exc:
            on_error(f"Gateway request failed: {exc}")
            return
        finally:
            for p in (tmp_path, cfg_path):
                if p:
                    try:
                        os.unlink(p)
                    except OSError:
                        pass

        if sse_error:
            on_error(sse_error)
            return

        if raw_non_sse and not content_chunks and not tool_calls_map:
            body_txt = "\n".join(raw_non_sse).strip()
            try:
                err_json = json.loads(body_txt)
                if isinstance(err_json, dict) and "error" in err_json:
                    on_error(format_gateway_error(err_json["error"], err_json["error"].get("code") if isinstance(err_json["error"], dict) else None))
                    return
            except Exception:
                pass
            on_error(f"Gateway response error: {body_txt[:400]}")
            return

        if rc != 0 and not content_chunks and not tool_calls_map:
            err_s = (stderr_bytes or b"").decode("utf-8", errors="replace").strip()
            on_error(err_s or f"curl exited with code {rc}")
            return

        if tool_calls_map and (finish_reason == "tool_calls" or not content_chunks):
            ordered_calls = [tool_calls_map[i] for i in sorted(tool_calls_map.keys())]
            messages.append({"role": "assistant", "content": None, "tool_calls": ordered_calls})
            for call in ordered_calls:
                tname = call["function"]["name"]
                raw_args = call["function"]["arguments"]
                on_status(f"scraping {tname}")
                try:
                    parsed_args = json.loads(raw_args) if raw_args else {}
                except json.JSONDecodeError:
                    parsed_args = {}
                result = await execute_tool(tname, parsed_args)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )
            on_status("thinking")
            continue

        full_text = "".join(content_chunks)
        messages.append({"role": "assistant", "content": full_text})
        on_done(full_text)
        return

    on_error("Exceeded maximum tool-calling rounds.")
