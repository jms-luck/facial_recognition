"""Test Virtual Fence analytics module.

Usage:
    conda activate adaface
    cd c:\\Users\\meena\\Desktop\\makethon\\IBVAP
    python -m test.test_virtual_fence              # run unit tests
    python -m test.test_virtual_fence webcam        # draw fence on webcam + live detection
"""
import sys
import os
import json
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np

from backend.analytics.virtual_fence import (
    VirtualFenceMonitor,
    _polygon_in_pixels,
    is_inside,
    get_monitor,
)
from backend.events.candidate_bus import bus


class FakeTrack:
    """Minimal track object matching what VirtualFenceMonitor.check() expects."""

    def __init__(self, track_id: str, position: tuple, category: str = "person"):
        self.track_id = track_id
        self.position = position
        self.category = category


# --- Unit tests ---

def test_polygon_in_pixels():
    """Normalized coords should convert to pixel coords."""
    print("\n[TEST] _polygon_in_pixels")
    fence_json = json.dumps([[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]])
    polygon = _polygon_in_pixels(fence_json, 1920, 1080)

    assert polygon is not None, "Polygon should not be None"
    assert polygon.shape == (4, 2), f"Expected shape (4,2), got {polygon.shape}"

    expected = np.array([
        [0.25 * 1920, 0.25 * 1080],
        [0.75 * 1920, 0.25 * 1080],
        [0.75 * 1920, 0.75 * 1080],
        [0.25 * 1920, 0.75 * 1080],
    ], dtype=np.float32)
    np.testing.assert_allclose(polygon, expected, atol=0.01)
    print("  PASS: Normalized -> pixel conversion correct")


def test_polygon_invalid_inputs():
    """Invalid/empty fence JSON should return None."""
    print("\n[TEST] _polygon_in_pixels — invalid inputs")
    assert _polygon_in_pixels(None, 1920, 1080) is None
    assert _polygon_in_pixels("", 1920, 1080) is None
    assert _polygon_in_pixels("not json", 1920, 1080) is None
    assert _polygon_in_pixels("[]", 1920, 1080) is None
    assert _polygon_in_pixels("[[0.1,0.1],[0.2,0.2]]", 1920, 1080) is None  # < 3 points
    print("  PASS: All invalid inputs return None")


def test_is_inside():
    """Point-in-polygon test using a square polygon."""
    print("\n[TEST] is_inside")
    polygon_px = np.array([
        [100, 100], [500, 100], [500, 500], [100, 500]
    ], dtype=np.float32)

    assert is_inside((300, 300), polygon_px) is True, "Center should be inside"
    assert is_inside((50, 50), polygon_px) is False, "Outside point should be outside"
    assert is_inside((600, 600), polygon_px) is False, "Far point should be outside"
    assert is_inside((100, 100), polygon_px) is True, "Vertex should be inside (on edge)"
    print("  PASS: Point-in-polygon checks correct")


def test_fence_entry_detection():
    """A track moving from outside to inside should produce a virtual_fence_entry."""
    print("\n[TEST] Fence entry detection")
    bus.drain()  # clear any existing candidates

    monitor = VirtualFenceMonitor("cam-test-entry")
    fence_json = json.dumps([[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]])
    frame_shape = (1080, 1920, 3)

    # Frame 1: track is outside the fence
    track_outside = FakeTrack("track-1", (100, 100))
    candidates = monitor.check([track_outside], fence_json, frame_shape)
    assert len(candidates) == 0, "First frame should not produce events (no prior state)"

    # Frame 2: track moves inside the fence
    track_inside = FakeTrack("track-1", (960, 540))
    candidates = monitor.check([track_inside], fence_json, frame_shape)
    assert len(candidates) == 1, f"Expected 1 entry event, got {len(candidates)}"
    assert candidates[0].event_type == "virtual_fence_entry"
    assert candidates[0].camera_id == "cam-test-entry"
    assert candidates[0].tracking_id == "track-1"
    assert candidates[0].details["direction"] == "entry"
    print("  PASS: Entry crossing detected correctly")


def test_fence_exit_detection():
    """A track moving from inside to outside should produce a virtual_fence_exit."""
    print("\n[TEST] Fence exit detection")
    bus.drain()

    monitor = VirtualFenceMonitor("cam-test-exit")
    fence_json = json.dumps([[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]])
    frame_shape = (1080, 1920, 3)

    # Frame 1: track starts inside
    track_inside = FakeTrack("track-2", (960, 540))
    monitor.check([track_inside], fence_json, frame_shape)

    # Frame 2: track moves outside
    track_outside = FakeTrack("track-2", (100, 100))
    candidates = monitor.check([track_outside], fence_json, frame_shape)
    assert len(candidates) == 1, f"Expected 1 exit event, got {len(candidates)}"
    assert candidates[0].event_type == "virtual_fence_exit"
    assert candidates[0].details["direction"] == "exit"
    print("  PASS: Exit crossing detected correctly")


def test_no_event_when_staying_inside():
    """A track remaining inside should NOT produce repeated events."""
    print("\n[TEST] No event when staying inside")
    bus.drain()

    monitor = VirtualFenceMonitor("cam-test-stay")
    fence_json = json.dumps([[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]])
    frame_shape = (1080, 1920, 3)

    # Frame 1: inside
    monitor.check([FakeTrack("track-3", (960, 540))], fence_json, frame_shape)
    # Frame 2: still inside (slightly different position)
    candidates = monitor.check([FakeTrack("track-3", (800, 400))], fence_json, frame_shape)
    assert len(candidates) == 0, "Should not fire when staying on the same side"
    # Frame 3: still inside
    candidates = monitor.check([FakeTrack("track-3", (700, 500))], fence_json, frame_shape)
    assert len(candidates) == 0, "Should not fire when staying on the same side"
    print("  PASS: No spurious events for stationary tracks")


def test_no_event_when_fence_disabled():
    """When fence_json is None, no events should fire."""
    print("\n[TEST] No event when fence is disabled (None)")
    bus.drain()

    monitor = VirtualFenceMonitor("cam-test-none")
    frame_shape = (1080, 1920, 3)

    candidates = monitor.check([FakeTrack("track-4", (960, 540))], None, frame_shape)
    assert len(candidates) == 0
    print("  PASS: Disabled fence produces no events")


def test_multiple_tracks():
    """Multiple tracks should be tracked independently."""
    print("\n[TEST] Multiple tracks independence")
    bus.drain()

    monitor = VirtualFenceMonitor("cam-test-multi")
    fence_json = json.dumps([[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]])
    frame_shape = (1080, 1920, 3)

    # Frame 1: both outside
    tracks = [
        FakeTrack("A", (100, 100)),
        FakeTrack("B", (50, 50)),
    ]
    monitor.check(tracks, fence_json, frame_shape)

    # Frame 2: A enters, B stays outside
    tracks = [
        FakeTrack("A", (960, 540)),
        FakeTrack("B", (50, 50)),
    ]
    candidates = monitor.check(tracks, fence_json, frame_shape)
    assert len(candidates) == 1, f"Only track A should trigger, got {len(candidates)}"
    assert candidates[0].tracking_id == "A"
    assert candidates[0].event_type == "virtual_fence_entry"
    print("  PASS: Multiple tracks tracked independently")


def test_stale_track_cleanup():
    """Tracks that disappear should be cleaned from memory."""
    print("\n[TEST] Stale track cleanup")
    bus.drain()

    monitor = VirtualFenceMonitor("cam-test-stale")
    fence_json = json.dumps([[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]])
    frame_shape = (1080, 1920, 3)

    # Frame 1: track present
    monitor.check([FakeTrack("stale-1", (960, 540))], fence_json, frame_shape)
    has_stale = any(k[1] == "stale-1" for k in monitor._last_inside)
    assert has_stale, "Track should be in memory"

    # Frame 2: track gone
    monitor.check([], fence_json, frame_shape)
    has_stale = any(k[1] == "stale-1" for k in monitor._last_inside)
    assert not has_stale, "Stale track should be removed"
    print("  PASS: Stale tracks cleaned up")


def test_get_monitor_singleton():
    """get_monitor should return the same instance for the same camera_id."""
    print("\n[TEST] get_monitor singleton")
    m1 = get_monitor("singleton-test")
    m2 = get_monitor("singleton-test")
    m3 = get_monitor("other-cam")
    assert m1 is m2, "Same camera_id should return same instance"
    assert m1 is not m3, "Different camera_id should return different instance"
    print("  PASS: Singleton behavior correct")


def test_bus_receives_candidates():
    """Candidates should be published to the global CandidateBus."""
    print("\n[TEST] CandidateBus integration")
    bus.drain()

    monitor = VirtualFenceMonitor("cam-test-bus")
    fence_json = json.dumps([[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]])
    frame_shape = (1080, 1920, 3)

    monitor.check([FakeTrack("bus-1", (100, 100))], fence_json, frame_shape)
    monitor.check([FakeTrack("bus-1", (960, 540))], fence_json, frame_shape)

    all_candidates = bus.drain()
    fence_candidates = [c for c in all_candidates if c.camera_id == "cam-test-bus"]
    assert len(fence_candidates) == 1
    assert fence_candidates[0].event_type == "virtual_fence_entry"
    print("  PASS: Events appear on the CandidateBus")


# --- Webcam interactive fence marking + live detection (3 zones) ---

NUM_FENCES = 3
FENCE_COLORS = [
    (0, 255, 0),    # Fence 1: Green
    (255, 0, 0),    # Fence 2: Blue
    (0, 165, 255),  # Fence 3: Orange
]
FENCE_NAMES = ["Zone-1 (Green)", "Zone-2 (Blue)", "Zone-3 (Orange)"]

FENCE_HEIGHT = 80       # base height in pixels for fence posts
FENCE_WIRE_COUNT = 4    # number of horizontal wire lines on each wall
FENCE_POST_WIDTH = 3    # thickness of vertical posts
SHADOW_OFFSET_X = 8     # ground shadow horizontal shift
SHADOW_OFFSET_Y = 4     # ground shadow vertical shift


def _perspective_height(y, frame_h):
    """Simple fallback height calculation for drawing phase."""
    depth_ratio = y / frame_h
    return int(FENCE_HEIGHT * (0.3 + 0.7 * depth_ratio))


class GroundPlaneEstimator:
    """Estimates a ground plane from the webcam using vanishing point heuristics.
    Dynamically adjusts fence height based on detected persons' feet positions."""

    def __init__(self, frame_w, frame_h):
        self.frame_w = frame_w
        self.frame_h = frame_h
        self.horizon_y = frame_h * 0.35  # default horizon line (upper third)
        self.person_heights = []  # (foot_y, pixel_height) samples for calibration
        self.calibrated_scale = None  # pixels-per-meter at frame bottom

    def update_from_persons(self, persons):
        """Use detected person bounding boxes to calibrate the ground plane.
        Taller persons closer to the bottom = near, shorter near top = far."""
        for det in persons:
            x1, y1, x2, y2 = det.bbox
            foot_y = y2
            pixel_height = y2 - y1
            if pixel_height > 30:
                self.person_heights.append((foot_y, pixel_height))
                if len(self.person_heights) > 50:
                    self.person_heights.pop(0)

        if len(self.person_heights) >= 3:
            feet = np.array(self.person_heights)
            # Linear fit: pixel_height = slope * foot_y + intercept
            # Higher foot_y (nearer) -> taller person in pixels
            coeffs = np.polyfit(feet[:, 0], feet[:, 1], 1)
            self.calibrated_scale = coeffs  # [slope, intercept]

    def get_height_at(self, y):
        """Get the fence post height at a given y-position, dynamically scaled
        based on ground plane depth estimation."""
        if self.calibrated_scale is not None:
            slope, intercept = self.calibrated_scale
            # Person height at this y gives us scale reference
            ref_person_h = slope * y + intercept
            # Fence is roughly 2m tall, average person 1.7m
            fence_h = ref_person_h * (2.0 / 1.7)
            return max(20, min(200, int(fence_h)))

        # Fallback: perspective estimation from horizon
        if y <= self.horizon_y:
            return 20  # very far away
        depth_ratio = (y - self.horizon_y) / (self.frame_h - self.horizon_y)
        return int(FENCE_HEIGHT * (0.3 + 0.7 * depth_ratio))

    def get_shadow_scale(self, y):
        """Shadow length scales with distance from camera (longer = farther)."""
        depth_ratio = y / self.frame_h
        return 0.5 + 0.5 * (1.0 - depth_ratio)


class FenceStabilizer:
    """Uses optical flow to keep fence anchored to the ground when camera moves."""

    def __init__(self):
        self.prev_gray = None
        self.accumulated_offset = np.array([0.0, 0.0])
        self.lk_params = dict(
            winSize=(21, 21),
            maxLevel=3,
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01),
        )

    def update(self, gray_frame, anchor_points):
        """Track anchor points between frames and return the motion-compensated
        positions. This makes the fence 'stick' to the ground."""
        if self.prev_gray is None or len(anchor_points) == 0:
            self.prev_gray = gray_frame.copy()
            return anchor_points, np.array([0.0, 0.0])

        pts = np.array(anchor_points, dtype=np.float32).reshape(-1, 1, 2)
        new_pts, status, _ = cv2.calcOpticalFlowPyrLK(
            self.prev_gray, gray_frame, pts, None, **self.lk_params
        )

        if new_pts is not None and status is not None:
            good_old = pts[status.flatten() == 1]
            good_new = new_pts[status.flatten() == 1]

            if len(good_old) >= 2:
                # Compute average motion (camera shift)
                motion = np.mean(good_new - good_old, axis=0).flatten()
                self.accumulated_offset += motion
            stabilized = []
            for pt in anchor_points:
                sx = pt[0] + int(self.accumulated_offset[0])
                sy = pt[1] + int(self.accumulated_offset[1])
                stabilized.append((sx, sy))
        else:
            stabilized = anchor_points

        self.prev_gray = gray_frame.copy()
        return stabilized, self.accumulated_offset.copy()

    def reset(self):
        self.prev_gray = None
        self.accumulated_offset = np.array([0.0, 0.0])


def _draw_ground_anchor(frame, x, y, color, scale=1.0):
    """Draw a ground anchor point — an elliptical base plate that looks like
    the post is bolted into the ground."""
    # Shadow ellipse beneath the post
    shadow_w = int(12 * scale)
    shadow_h = int(6 * scale)
    cv2.ellipse(frame, (x, y + 3), (shadow_w, shadow_h), 0, 0, 360, (30, 30, 30), -1)
    # Base plate
    plate_w = int(8 * scale)
    plate_h = int(4 * scale)
    cv2.ellipse(frame, (x, y), (plate_w, plate_h), 0, 0, 360, color, -1)
    cv2.ellipse(frame, (x, y), (plate_w, plate_h), 0, 0, 360, (255, 255, 255), 1)


def _draw_ground_shadow(frame, points_px, top_points, frame_h, color):
    """Project a ground shadow from the fence — shifts toward a light source."""
    shadow_color = (30, 30, 30)
    n = len(points_px)
    for i in range(n):
        j = (i + 1) % n
        bx1, by1 = points_px[i]
        bx2, by2 = points_px[j]

        # Shadow offset scales with height (taller fence = longer shadow)
        h1 = top_points[i][1] - by1  # negative (upward)
        h2 = top_points[j][1] - by2
        sx1 = bx1 + int(abs(h1) * 0.3)
        sy1 = by1 + int(abs(h1) * 0.15)
        sx2 = bx2 + int(abs(h2) * 0.3)
        sy2 = by2 + int(abs(h2) * 0.15)

        shadow_poly = np.array([
            [bx1, by1], [bx2, by2], [sx2, sy2], [sx1, sy1]
        ], dtype=np.int32)
        overlay = frame.copy()
        cv2.fillPoly(overlay, [shadow_poly], shadow_color)
        cv2.addWeighted(overlay, 0.3, frame, 0.7, 0, frame)


def _draw_3d_fence(frame, points_px, color, frame_h, ground_estimator=None):
    """Render a polygon fence in 3D perspective dynamically attached to ground.
    Uses ground plane estimation for realistic height scaling."""
    n = len(points_px)
    if n < 3:
        return None

    # Compute top points using dynamic ground-plane height
    top_points = []
    for (x, y) in points_px:
        if ground_estimator:
            h = ground_estimator.get_height_at(y)
        else:
            depth_ratio = y / frame_h
            h = int(FENCE_HEIGHT * (0.3 + 0.7 * depth_ratio))
        top_points.append((x, y - h))

    # Ground shadow (drawn first, behind everything)
    _draw_ground_shadow(frame, points_px, top_points, frame_h, color)

    # Semi-transparent ground fill (restricted zone)
    overlay = frame.copy()
    ground_poly = np.array(points_px, dtype=np.int32)
    cv2.fillPoly(overlay, [ground_poly], color)
    cv2.addWeighted(overlay, 0.12, frame, 0.88, 0, frame)

    # Ground perimeter line (thick, looks embedded in ground)
    cv2.polylines(frame, [ground_poly], isClosed=True, color=color, thickness=3)

    # Draw each wall segment
    for i in range(n):
        j = (i + 1) % n
        bx1, by1 = points_px[i]
        bx2, by2 = points_px[j]
        tx1, ty1 = top_points[i]
        tx2, ty2 = top_points[j]

        # Semi-transparent wall panel
        wall_pts = np.array([[bx1, by1], [bx2, by2], [tx2, ty2], [tx1, ty1]], dtype=np.int32)
        wall_overlay = frame.copy()
        cv2.fillPoly(wall_overlay, [wall_pts], color)
        cv2.addWeighted(wall_overlay, 0.08, frame, 0.92, 0, frame)

        # Horizontal wire lines
        for w in range(1, FENCE_WIRE_COUNT + 1):
            t = w / (FENCE_WIRE_COUNT + 1)
            wx1 = int(bx1 + t * (tx1 - bx1))
            wy1 = int(by1 + t * (ty1 - by1))
            wx2 = int(bx2 + t * (tx2 - bx2))
            wy2 = int(by2 + t * (ty2 - by2))
            cv2.line(frame, (wx1, wy1), (wx2, wy2), color, 1)

        # Top rail
        cv2.line(frame, (tx1, ty1), (tx2, ty2), color, 2)

        # Chain-link mesh
        seg_len = np.sqrt((bx2 - bx1) ** 2 + (by2 - by1) ** 2)
        num_diamonds = max(2, int(seg_len / 35))
        faded = (color[0] // 3, color[1] // 3, color[2] // 3)
        for d in range(num_diamonds):
            t1 = d / num_diamonds
            t2 = (d + 1) / num_diamonds
            blx = int(bx1 + t1 * (bx2 - bx1))
            bly = int(by1 + t1 * (by2 - by1))
            trx = int(tx1 + t2 * (tx2 - tx1))
            try_ = int(ty1 + t2 * (ty2 - ty1))
            cv2.line(frame, (blx, bly), (trx, try_), faded, 1)
            brx = int(bx1 + t2 * (bx2 - bx1))
            bry = int(by1 + t2 * (by2 - by1))
            tlx = int(tx1 + t1 * (tx2 - tx1))
            tly = int(ty1 + t1 * (ty2 - ty1))
            cv2.line(frame, (brx, bry), (tlx, tly), faded, 1)

    # Vertical posts with ground anchors
    for i in range(n):
        bx, by = points_px[i]
        tx, ty = top_points[i]

        # Scale factor for anchor based on depth
        depth_scale = 0.6 + 0.4 * (by / frame_h)

        # Ground anchor (base plate bolted to ground)
        _draw_ground_anchor(frame, bx, by, color, scale=depth_scale)

        # Vertical post
        cv2.line(frame, (bx, by), (tx, ty), color, FENCE_POST_WIDTH)

        # Post cap (pointed top)
        cv2.circle(frame, (tx, ty), 3, (255, 255, 255), -1)
        cv2.circle(frame, (tx, ty), 5, color, 1)

    # Intermediate posts along each wall (one midpoint post per segment)
    for i in range(n):
        j = (i + 1) % n
        bx1, by1 = points_px[i]
        bx2, by2 = points_px[j]
        seg_len = np.sqrt((bx2 - bx1) ** 2 + (by2 - by1) ** 2)
        num_mid_posts = max(1, int(seg_len / 60))
        for p in range(1, num_mid_posts + 1):
            t = p / (num_mid_posts + 1)
            mx = int(bx1 + t * (bx2 - bx1))
            my = int(by1 + t * (by2 - by1))
            if ground_estimator:
                mh = ground_estimator.get_height_at(my)
            else:
                mh = int(FENCE_HEIGHT * (0.3 + 0.7 * (my / frame_h)))
            mtx, mty = mx, my - mh
            depth_scale = 0.5 + 0.3 * (my / frame_h)
            _draw_ground_anchor(frame, mx, my, color, scale=depth_scale * 0.7)
            cv2.line(frame, (mx, my), (mtx, mty), color, 2)
            cv2.circle(frame, (mtx, mty), 2, color, -1)

    # Zone label at centroid above fence
    cx = int(np.mean([p[0] for p in top_points]))
    cy = int(np.mean([p[1] for p in top_points]))
    return (cx, cy)

current_points = []
current_fence_done = False


def _mouse_callback(event, x, y, flags, param):
    """Left-click to add point, right-click to close polygon."""
    global current_points, current_fence_done
    if current_fence_done:
        return
    if event == cv2.EVENT_LBUTTONDOWN:
        current_points.append((x, y))
    elif event == cv2.EVENT_RBUTTONDOWN:
        if len(current_points) >= 3:
            current_fence_done = True


def _draw_fence_phase(cap, fence_idx, existing_fences, frame_w, frame_h):
    """Draw one fence on the webcam. Returns list of pixel points or None if quit."""
    global current_points, current_fence_done
    current_points = []
    current_fence_done = False

    color = FENCE_COLORS[fence_idx]
    name = FENCE_NAMES[fence_idx]

    while not current_fence_done:
        ret, frame = cap.read()
        if not ret:
            return None

        # Draw already-completed fences in 3D
        for i, pts in enumerate(existing_fences):
            label_pos = _draw_3d_fence(frame, pts, FENCE_COLORS[i], frame.shape[0])
            if label_pos:
                cv2.putText(frame, FENCE_NAMES[i], (label_pos[0] - 40, label_pos[1]),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, FENCE_COLORS[i], 2)

        # Draw current fence being drawn — show posts at placed points
        for i, pt in enumerate(current_points):
            h = _perspective_height(pt[1], frame.shape[0])
            top_pt = (pt[0], pt[1] - h)
            cv2.line(frame, pt, top_pt, color, FENCE_POST_WIDTH)
            cv2.circle(frame, top_pt, 4, color, -1)
            cv2.circle(frame, pt, 5, color, -1)
            if i > 0:
                prev = current_points[i - 1]
                prev_top = (prev[0], prev[1] - _perspective_height(prev[1], frame.shape[0]))
                cv2.line(frame, prev, pt, color, 2)
                cv2.line(frame, prev_top, top_pt, color, 2)
                # Wire lines on the wall being drawn
                for w in range(1, FENCE_WIRE_COUNT + 1):
                    t = w / (FENCE_WIRE_COUNT + 1)
                    wx1 = int(prev[0] + t * (prev_top[0] - prev[0]))
                    wy1 = int(prev[1] + t * (prev_top[1] - prev[1]))
                    wx2 = int(pt[0] + t * (top_pt[0] - pt[0]))
                    wy2 = int(pt[1] + t * (top_pt[1] - pt[1]))
                    cv2.line(frame, (wx1, wy1), (wx2, wy2), color, 1)

        cv2.putText(frame,
                    f"Drawing {name} ({fence_idx+1}/{NUM_FENCES}) | Vertices: {len(current_points)}",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        cv2.putText(frame, "Left-click=add | Right-click=close | R=reset | Q=quit",
                    (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        cv2.imshow("Virtual Fence - 3 Zones", frame)
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            return None
        elif key == ord('r'):
            current_points = []
            current_fence_done = False

    return list(current_points)


def webcam_fence_demo():
    """Interactive webcam demo with 3 independent fence zones.

    Phase 1 — Draw 3 fence boundaries one after another.
    Phase 2 — YOLO detects persons; each zone fires its own entry/exit events.

    Controls:
        Left-click   : Add a fence vertex
        Right-click  : Close current polygon, move to next
        'r'          : Reset current fence points
        'q'          : Quit
    """
    from backend.detection.yolo import get_detector
    from backend.analytics.virtual_fence import VirtualFenceMonitor

    print("\n" + "=" * 60)
    print("Virtual Fence — 3 Zone Webcam Boundary Marking")
    print("=" * 60)
    print(f"\nYou will draw {NUM_FENCES} fence zones one by one.")
    print("  Left-click  : place a vertex")
    print("  Right-click : close polygon (need >= 3 points)")
    print("  'r'         : reset current fence")
    print("  'q'         : quit\n")

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("ERROR: Could not open webcam")
        return

    cv2.namedWindow("Virtual Fence - 3 Zones")
    cv2.setMouseCallback("Virtual Fence - 3 Zones", _mouse_callback)

    frame_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    # --- Phase 1: Draw 3 fences sequentially ---
    all_fences_px = []  # list of 3 polygon point lists (pixel coords)

    for fence_idx in range(NUM_FENCES):
        print(f"  Draw {FENCE_NAMES[fence_idx]}...")
        points = _draw_fence_phase(cap, fence_idx, all_fences_px, frame_w, frame_h)
        if points is None:
            cap.release()
            cv2.destroyAllWindows()
            return
        all_fences_px.append(points)
        print(f"    Closed with {len(points)} vertices.")

    # Convert all to normalized JSON and numpy arrays
    all_fence_json = []
    all_fence_np = []
    for pts in all_fences_px:
        normalized = [[x / frame_w, y / frame_h] for (x, y) in pts]
        all_fence_json.append(json.dumps(normalized))
        all_fence_np.append(np.array(pts, dtype=np.int32))

    print(f"\nAll {NUM_FENCES} fences drawn!")
    print("\nPhase 2: LIVE DETECTION — watching for crossings on all 3 zones...")
    print("  Press 'q' to quit, 'r' to redraw all fences\n")

    # --- Phase 2: Live detection with 3 monitors + dynamic ground attachment ---
    detector = get_detector()
    monitors = [VirtualFenceMonitor(f"webcam-zone-{i+1}") for i in range(NUM_FENCES)]
    bus.drain()

    ground_estimator = GroundPlaneEstimator(frame_w, frame_h)
    stabilizer = FenceStabilizer()
    event_log = []

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        t0 = time.time()
        detections = detector.infer(frame, camera_id="webcam-fence-test")
        elapsed = (time.time() - t0) * 1000

        persons = [d for d in detections if d.category == "person"]

        # Update ground plane estimation from detected persons
        ground_estimator.update_from_persons(persons)

        # Stabilize fence points using optical flow (attach to ground)
        all_anchor_pts = [pt for pts in all_fences_px for pt in pts]
        stabilized_all, motion = stabilizer.update(gray, all_anchor_pts)

        # Rebuild per-fence stabilized points
        stabilized_fences = []
        idx = 0
        for pts in all_fences_px:
            stabilized_fences.append(stabilized_all[idx:idx + len(pts)])
            idx += len(pts)

        # Build tracks from person detections (center of bbox)
        tracks = []
        for i, det in enumerate(persons):
            x1, y1, x2, y2 = det.bbox
            cx = (x1 + x2) / 2
            cy = (y1 + y2) / 2
            tracks.append(FakeTrack(f"person-{i}", (cx, cy), "person"))

        # Check all 3 fences for crossings (using stabilized positions)
        for fence_idx in range(NUM_FENCES):
            candidates = monitors[fence_idx].check(tracks, all_fence_json[fence_idx], frame.shape)
            for c in candidates:
                entry = f"[{time.strftime('%H:%M:%S')}] {FENCE_NAMES[fence_idx]}: {c.event_type}"
                event_log.append((entry, FENCE_COLORS[fence_idx]))
                print(f"  EVENT: {entry}")
                if len(event_log) > 8:
                    event_log.pop(0)

        # Draw all 3 fence polygons in 3D — dynamically grounded
        for fence_idx in range(NUM_FENCES):
            color = FENCE_COLORS[fence_idx]
            fence_pts = stabilized_fences[fence_idx]
            label_pos = _draw_3d_fence(frame, fence_pts, color, frame_h, ground_estimator)
            if label_pos:
                cv2.putText(frame, FENCE_NAMES[fence_idx], (label_pos[0] - 40, label_pos[1] - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

        # Draw person detections with per-zone status
        for det in persons:
            x1, y1, x2, y2 = [int(v) for v in det.bbox]
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2

            inside_zones = []
            for fence_idx in range(NUM_FENCES):
                if is_inside((cx, cy), np.array(stabilized_fences[fence_idx], dtype=np.float32)):
                    inside_zones.append(fence_idx)

            if inside_zones:
                box_color = FENCE_COLORS[inside_zones[0]]
                zone_labels = ",".join([str(z + 1) for z in inside_zones])
                label = f"IN Zone {zone_labels}"
            else:
                box_color = (200, 200, 200)
                label = "outside"

            cv2.rectangle(frame, (x1, y1), (x2, y2), box_color, 2)
            cv2.putText(frame, label, (x1, y1 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, box_color, 2)
            cv2.circle(frame, (cx, cy), 4, box_color, -1)

        # HUD with ground calibration status
        fps = 1000.0 / elapsed if elapsed > 0 else 0
        cal_status = "calibrated" if ground_estimator.calibrated_scale is not None else "estimating..."
        cv2.putText(frame, f"FPS: {fps:.1f} | Persons: {len(persons)} | Ground: {cal_status}",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

        # Event log overlay
        for i, (entry, color) in enumerate(event_log):
            cv2.putText(frame, entry, (10, frame_h - 20 - i * 22),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 2)

        cv2.imshow("Virtual Fence - 3 Zones", frame)
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            break
        elif key == ord('r'):
            # Redraw all fences
            all_fences_px = []
            event_log = []
            print("\n  All fences reset — redraw 3 zones.")
            for fence_idx in range(NUM_FENCES):
                print(f"  Draw {FENCE_NAMES[fence_idx]}...")
                points = _draw_fence_phase(cap, fence_idx, all_fences_px, frame_w, frame_h)
                if points is None:
                    cap.release()
                    cv2.destroyAllWindows()
                    return
                all_fences_px.append(points)
                print(f"    Closed with {len(points)} vertices.")
            all_fence_json = []
            all_fence_np = []
            for pts in all_fences_px:
                normalized = [[x / frame_w, y / frame_h] for (x, y) in pts]
                all_fence_json.append(json.dumps(normalized))
                all_fence_np.append(np.array(pts, dtype=np.int32))
            monitors = [VirtualFenceMonitor(f"webcam-zone-{i+1}-r") for i in range(NUM_FENCES)]
            stabilizer.reset()
            ground_estimator = GroundPlaneEstimator(frame_w, frame_h)
            print(f"  All {NUM_FENCES} fences redrawn. Resuming detection...\n")

    cap.release()
    cv2.destroyAllWindows()
    print("\nDone.")


# --- Run all tests ---

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "webcam":
        webcam_fence_demo()
        sys.exit(0)

    print("=" * 60)
    print("Virtual Fence Test Suite")
    print("=" * 60)

    tests = [
        test_polygon_in_pixels,
        test_polygon_invalid_inputs,
        test_is_inside,
        test_fence_entry_detection,
        test_fence_exit_detection,
        test_no_event_when_staying_inside,
        test_no_event_when_fence_disabled,
        test_multiple_tracks,
        test_stale_track_cleanup,
        test_get_monitor_singleton,
        test_bus_receives_candidates,
    ]

    passed = 0
    failed = 0
    for test_fn in tests:
        try:
            test_fn()
            passed += 1
        except AssertionError as e:
            print(f"  FAIL: {e}")
            failed += 1
        except Exception as e:
            print(f"  ERROR: {type(e).__name__}: {e}")
            failed += 1

    print(f"\n{'=' * 60}")
    print(f"Results: {passed} passed, {failed} failed, {passed + failed} total")
    print("=" * 60)
    sys.exit(0 if failed == 0 else 1)
