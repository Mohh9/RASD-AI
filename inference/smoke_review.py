"""Corroborate uncertain smoke boxes with localized change in a fixed video feed."""

import cv2
import numpy as np

from inference.core import iou

SIZE = (320, 180)


class SmokeReview:
    """Keep independent temporal evidence for each camera or video session.

    The background check can support or reject an existing model detection. It
    never emits a detection, modifies a confidence score, or invents a box.
    """

    def __init__(self):
        self.background = None
        self.last_time = None
        self.anchor_time = None
        self.mask = None

    def _motion(self, frame, now):
        sample = cv2.resize(frame, SIZE, interpolation=cv2.INTER_AREA)
        gray = cv2.GaussianBlur(cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY), (5, 5), 0)
        current = gray.astype(np.float32)
        if (self.background is None or now < self.last_time or now - self.last_time > 2):
            self.background = current
            self.last_time = self.anchor_time = now
            return None

        elapsed = now - self.last_time
        self.last_time = now
        delta = current - self.background
        offset = float(np.median(delta))
        distance = np.abs(delta - offset)
        changed = distance >= 5
        if float(np.mean(distance >= 12)) > .46:
            # A cut, substantial camera movement, or a failed exposure match
            # makes the old background unsuitable for corroboration.
            self.background = current
            self.anchor_time = now
            return None
        # Adapt normally to small illumination changes but absorb new objects
        # slowly to keep a weak, slowly growing plume distinguishable.
        stable_alpha = min(1., elapsed / 2)
        changed_alpha = min(1., elapsed / 24)
        rates = np.where(changed, np.float32(changed_alpha), np.float32(stable_alpha))
        self.background += delta * rates
        return changed if now - self.anchor_time >= .35 else None

    @staticmethod
    def _measure(hit, mask, width, height):
        x1, y1, x2, y2 = hit.xyxy
        a, c = (int(np.clip(round(x*SIZE[0]/width), 0, SIZE[0])) for x in (x1, x2))
        b, d = (int(np.clip(round(y*SIZE[1]/height), 0, SIZE[1])) for y in (y1, y2))
        area = (c-a)*(d-b) / (SIZE[0]*SIZE[1])
        if c <= a or d <= b:
            return 0., 0.
        return area, (float(mask[b:d, a:c].mean()) if mask is not None else 0.)

    def review(self, frame, hits, threshold, now):
        self.mask = self._motion(frame, now)
        return self.filter(frame, hits, threshold)

    def filter(self, frame, hits, threshold):
        mask = self.mask
        global_change = float(mask.mean()) if mask is not None else 0.
        height, width = frame.shape[:2]
        keep, smoke = [], []
        for hit in hits:
            if hit.label != "smoke":
                keep.append(hit)
                continue
            if hit.confidence < threshold:
                continue
            area, support = self._measure(hit, mask, width, height)
            if not area:
                continue
            required = max(.13, .045 + global_change * 1.3)
            if area > .12:
                required = max(required, .22)
            # Strong model evidence can still flag a plume already present
            # when monitoring starts. Large, uncertain boxes must evolve.
            strong = hit.confidence >= max(threshold, .62 if area < .22 else .78)
            if strong or (mask is not None and support >= required):
                smoke.append((hit, .65*hit.confidence + .35*support - .3*area))
        accepted = []
        for hit, _ in sorted(smoke, key=lambda candidate: candidate[1], reverse=True):
            if not any(iou(hit.xyxy, previous.xyxy) >= .35 for previous in accepted):
                accepted.append(hit)
        return keep + accepted
