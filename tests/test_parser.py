"""Radio parser tests: the shapes ASR actually produces for the same transmission must parse the same way."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from pipeline.fusion.fuse import Site, normalize, parse  # noqa: E402

SITE = Site()


def kinds(text, role):
    return [(s["kind"], s.get("item") or s.get("zone") or s.get("place"), s.get("people"))
            for s in parse(text, role, SITE)["statements"]]


def test_digit_words_join_after_tag_words_only():
    assert normalize("Close valve two-oh-five.") == "close valve 205."
    assert normalize("closing valve to oh five") == "closing valve 205"
    assert normalize("Closing valve 2-0-5") == "closing valve 205"
    assert normalize("press three for maintenance") == "press 3 for maintenance"
    assert normalize("Two on the press.") == "two on the press."


def test_order_and_readback():
    assert kinds("Mike, close valve two-oh-five. Use the walkway.", "control") == [
        ("operate_order", "V-205", None), ("location_order", "walkway", None)]
    assert kinds("Closing valve 205, on the walkway", "field") == [
        ("operate_readback", "V-205", None), ("location_claim", "walkway", None)]
    assert kinds("Copy.", "field") == [("ack_only", None, None)]
    assert parse("Mike, read back.", "control", SITE)["addressee"] == "mike"


def test_staffing_claims_and_observations():
    assert ("staffing_order", "PRESS 3", 2) in kinds("Line two, trial strokes on press three. Two on the press.", "control")
    assert ("staffing_claim", "PRESS 3", 2) in kinds("Trial strokes, two on press three.", "field")
    # "camera shows one on the press" is an observation, not an instruction
    assert kinds("Line two, stop press three. Camera shows one on the press.", "control") == [
        ("operate_order", "PRESS 3", None)]


def test_keep_out():
    assert kinds("Line 2, press three for maintenance, keep out of the press area.", "control") == [
        ("keep_out_order", "PRESS 3", None)]
