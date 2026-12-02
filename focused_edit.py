"""Resolve the active editable node with the same window checks as dictation."""
from voice_options import capture_target

def focused_field(whole, identifier):
    target = capture_target({'voice_output': 'paste'})
    if target is None or target[0] != identifier:
        return None
    _, node, _, size = target
    from gi.repository import Atspi
    if whole:
        return node, Atspi.Text.get_text(node, 0, size)
    if not node.get_n_selections():
        return None
    span = Atspi.Text.get_selection(node, 0)
    if (span.start_offset, span.end_offset) != (0, size):
        return None
    return node, Atspi.Text.get_text(node, 0, size)
