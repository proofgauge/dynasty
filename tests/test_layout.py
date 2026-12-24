from dynasty.layout import generation_progress, layout_timeline, layout_tree, visibility
from dynasty.models import load_preset


def test_tree_layout_places_every_person():
    doc = load_preset("tudors")
    tree = layout_tree(doc, (40, 80, 1200, 700))
    assert set(tree.nodes) == {p.id for p in doc.people}
    for node in tree.nodes.values():
        assert 40 <= node.x <= 1200
        assert 80 <= node.y <= 700
        assert node.r >= 12


def test_timeline_has_parallel_lanes():
    doc = load_preset("julio-claudian")
    timeline = layout_timeline(doc, (20, 40, 900, 500))
    assert timeline.lanes[0]
    assert len(timeline.lanes) == 1 + len(doc.parallel)
    assert timeline.bars
    x0 = timeline.x_for_year(doc.start_year)
    x1 = timeline.x_for_year(doc.end_year)
    assert x1 > x0


def test_visibility_and_generation_progress():
    doc = load_preset("julio-claudian")
    augustus = doc.person_map()["augustus"]
    nero = doc.person_map()["nero"]
    assert visibility(augustus, doc, -27) > 0
    assert visibility(nero, doc, 20) == 0
    assert visibility(nero, doc, 54) > 0
    assert generation_progress(doc, doc.end_year) == 1.0
