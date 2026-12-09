-- Experimental thin Neovim frontend for viframe (requires Neovim >= 0.10 for vim.system)
local M = {}

local ns = vim.api.nvim_create_namespace("viframe_nvim")

local function open_float(title, lines)
  local buf = vim.api.nvim_create_buf(false, true)
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, lines)
  vim.bo[buf].modifiable = false
  vim.bo[buf].bufhidden = "wipe"

  local width = math.min(vim.o.columns - 6, 96)
  local height = math.min(vim.o.lines - 6, math.max(12, #lines))
  local win = vim.api.nvim_open_win(buf, true, {
    relative = "editor",
    width = width,
    height = height,
    row = math.floor((vim.o.lines - height) / 2),
    col = math.floor((vim.o.columns - width) / 2),
    style = "minimal",
    border = "rounded",
    title = " " .. (title or "viframe") .. " ",
    title_pos = "center",
  })

  if #lines > 0 then
    vim.api.nvim_buf_set_extmark(buf, ns, 0, 0, {
      line_hl_group = "Title",
    })
  end
  vim.keymap.set("n", "q", function()
    if vim.api.nvim_win_is_valid(win) then
      vim.api.nvim_win_close(win, true)
    end
  end, { buffer = buf, nowait = true })
end

function M.open(prompt)
  local req = (prompt and prompt ~= "")
    and vim.json.encode({ cmd = "prompt", text = prompt, width = 88 })
    or vim.json.encode({ cmd = "welcome", width = 88 })

  vim.system(
    { "viframe", "--json-lines" },
    { stdin = req .. "\n" .. vim.json.encode({ cmd = "quit" }) .. "\n", text = true },
    function(res)
      vim.schedule(function()
        if res.code ~= 0 or not res.stdout or res.stdout == "" then
          vim.notify("viframe.nvim error: " .. (res.stderr or "failed"), vim.log.levels.ERROR)
          return
        end
        local first_line = vim.split(res.stdout, "\n", { trimempty = true })[1]
        local ok, pkt = pcall(vim.json.decode, first_line)
        if not ok or type(pkt) ~= "table" then
          vim.notify("viframe.nvim invalid JSON response", vim.log.levels.ERROR)
          return
        end
        open_float(pkt.title or "viframe", pkt.lines or {})
      end)
    end
  )
end

return M
