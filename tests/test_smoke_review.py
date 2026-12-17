import numpy as np

from inference.core import Detection
from inference.smoke_review import SmokeReview


def test_moving_plume_supports_uncertain_smoke_but_not_static_wall():
    review = SmokeReview()
    clean = np.full((180, 320, 3), 140, dtype=np.uint8)
    wall = Detection("smoke", .21, (30, 10, 155, 150))
    plume = Detection("smoke", .19, (234, 109, 285, 154))
    fire = Detection("fire", .42, (260, 154, 270, 165))
    assert review.review(clean, [wall, fire], .15, 0) == [fire]
    current = clean.copy()
    current[114:151, 237:280] = 106
    assert review.review(current, [wall, plume, fire], .15, .75) == [fire, plume]


def test_scene_cut_restarts_weak_smoke_confirmation():
    review = SmokeReview()
    clean = np.full((180, 320, 3), 140, dtype=np.uint8)
    weak = Detection("smoke", .28, (30, 10, 155, 150))
    strong = Detection("smoke", .74, (200, 60, 270, 125))
    review.review(clean, [], .15, 0)
    cut = clean.copy()
    cut[:, :152] = 18
    cut[:, 152:] = 230
    assert review.review(cut, [weak, strong], .15, .75) == [strong]


def test_lighting_shift_is_not_localized_evidence():
    review = SmokeReview()
    clean = np.full((180, 320, 3), 140, dtype=np.uint8)
    weak = Detection("smoke", .25, (30, 10, 155, 150))
    review.review(clean, [], .15, 0)
    assert review.review(clean + 30, [weak], .15, .75) == []
