"""Native and TrackMate exchange checks using actual OrganoidTracker code."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

sys.path.insert(0, str(Path(__file__).parent / "OrganoidTracker"))
from organoid_tracker.core import TimePoint
from organoid_tracker.core.experiment import Experiment
from organoid_tracker.core.position import Position
from organoid_tracker.core.resolution import ImageResolution, ImageTimings
from organoid_tracker.imaging import io, trackmate_io

experiment = Experiment()
experiment.images.set_resolution(ImageResolution(0.5, 0.5, 2, 2))
experiment.images.set_timings(ImageTimings(0, np.array([0., 2., 7.])))
experiment.images.offsets.update_offset(10, 0, 0, 0, 2)
points = [Position(20 + i, 5, 3, time_point_number=i) for i in range(3)]
for point in points:
    experiment.positions.add(point)
for first, second in zip(points, points[1:]):
    experiment.links.add_link(first, second)
experiment.links.set_link_data(points[0], points[1], "review_confidence", 0.75)

with TemporaryDirectory() as directory:
    aut = str(Path(directory) / "test.aut")
    xml = str(Path(directory) / "test.xml")
    io.save_data_to_json(experiment, aut)
    native = io.load_data_file(aut)
    assert native.images.offsets.of_time_point(TimePoint(0)).x == 10
    assert native.images.timings().get_time_m_since_start(TimePoint(2)) == 7
    assert native.links.get_link_data(points[0], points[1], "review_confidence") == 0.75
    print("Native AUT round-trip preserved 10px offset, 7min irregular timestamp and link metadata")
    trackmate_io.save_tracking_data(experiment, xml)
    other = trackmate_io.load_data_file(xml, 0, 2)
    first_point = next(iter(other.positions.of_time_point(TimePoint(0))))
    raw_image_x = first_point.x - other.images.offsets.of_time_point(TimePoint(0)).x
    assert raw_image_x == 20
    print("TrackMate round-trip raw-image x:", raw_image_x,
          "; original raw-image x:", points[0].x - experiment.images.offsets.of_time_point(TimePoint(0)).x)
    print("TrackMate round-trip time at frame2:", other.images.timings().get_time_m_since_start(TimePoint(2)),
          "; original 7min")
    print("TrackMate round-trip custom link metadata:", other.links.get_link_data(points[0], points[1], "review_confidence"))
