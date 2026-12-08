"""OpenUI Lang 1.0 parser, evaluator, schema validator, and statement merger."""

from .evaluator import EvaluationResult, evaluate_program, serialize_tree
from .lexer import auto_close, extract_fences, strip_comments, strip_protocol_markers
from .merge import merge_statements
from .parser import LibrarySchema, ParseResult, StreamingParser, parse_program
from .validator import parse_structured_rules, validate_field

__all__ = [
    "EvaluationResult",
    "LibrarySchema",
    "ParseResult",
    "StreamingParser",
    "auto_close",
    "evaluate_program",
    "extract_fences",
    "merge_statements",
    "parse_program",
    "parse_structured_rules",
    "serialize_tree",
    "strip_comments",
    "strip_protocol_markers",
    "validate_field",
]
