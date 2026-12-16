from inference.core import Confirmation, Detection, iou, merge_tiles
from datasets.prepare import convert_boxes


def test_temporal_requires_consistent_location_and_rearms():
    origin = Detection("smoke", 0.45, (0, 0, 20, 20))
    shifted = Detection("smoke", 0.75, (1, 1, 20, 20))
    distant = Detection("smoke", 0.77, (80, 80, 100, 100))
    track = Confirmation(frames=2, rearm=2)
    assert track.update([origin]) == []
    assert track.update([distant]) == []
    assert track.update([origin]) == []
    assert track.update([shifted]) == [shifted]
    assert track.update([origin, distant]) == []
    assert track.update([]) == track.update([]) == []
    assert track.update([origin]) == []
    assert track.update([shifted]) == [shifted]


def test_yolo_annotation_and_iou():
    assert convert_boxes([["fire", 10, 20, 40, 60]], 100, 100) == [
        "1 0.2500000 0.4000000 0.3000000 0.4000000"
    ]
    assert iou((0,0,10,10),(0,0,10,10)) == 1
    assert iou((0,0,10,10),(10,10,20,20)) == 0


def test_tile_overlap_keeps_strongest_per_class():
    strongest = Detection("fire", 0.8, (10, 10, 40, 40))
    duplicate = Detection("fire", 0.5, (12, 10, 42, 40))
    smoke = Detection("smoke", 0.7, (12, 10, 42, 40))
    second_fire = Detection("fire", 0.6, (45, 45, 65, 65))
    assert merge_tiles([duplicate, second_fire, smoke, strongest]) == [strongest, smoke, second_fire]
