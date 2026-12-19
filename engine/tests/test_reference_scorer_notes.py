"""analyze.py's reference scorer scores a player's tag notes from the story, since builds ship them without scores.
usage: ../alphape-backend-master/.venv/bin/python engine/tests/test_reference_scorer_notes.py   (needs pandas)"""
import os, sys
ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ENGINE, "tools"), os.path.join(ENGINE, "tools", "verify")]
try:
    import analyze
except ImportError as e:
    print(f"skip: {e}"); sys.exit(0)

story = {"scenes": {"s1": {"choices": [{"id": "a", "tags": [{"tag": "IC.status", "note": "[-1] big lunch"}]},
                                       {"id": "b", "tags": [{"tag": "IC.status", "note": "[+1] skipped lunch"}]}]}}}
assert analyze.note_scores(story) == {("IC.status", "big lunch"): -1, ("IC.status", "skipped lunch"): 1}
tag = lambda seq, note: {"event_type": "tag_observed", "client_seq": seq, "scene_id": "s1", "payload": {"tag": "IC.status", "note": note}}
pick = {"event_type": "option_chosen", "client_seq": 1, "scene_id": "s1", "option_id": "a", "payload": {}}
seen = {}
analyze.tags_to_traits = lambda t: seen.setdefault("t", t)
analyze.score_runtime(story, [pick, tag(2, "big lunch")])
assert seen.pop("t") == {"IC.status": (-1, 1)}, "a stripped note must score from the story"
analyze.score_runtime(story, [pick, tag(2, "[+1] skipped lunch")])
assert seen.pop("t") == {"IC.status": (1, 1)}, "an old run's scored note must still count"
analyze.score_runtime(story, [pick, tag(2, "a note the story never wrote")])
assert seen.pop("t") == {}, "anti: a note the story never wrote must not score"
print("ok")
