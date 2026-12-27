# IRMotionExtraction
An IR camera designed to detect motion in blood vessels 

## Video display

`VideoDisp` provides a fullscreen Tkinter video panel and MP4 recording:

```python
from VideoDisp import BGRFrame, VideoDisp

display = VideoDisp.get_ref()
display.Start()
display.display_bgr_frame(BGRFrame(frame))
```

The display settings (`disp_brightness`, `mask_threashold`, and
`brightness_boost`) are stored in `~/.VideoDisp.cfg`. Use
`display.start_recording()` and `display.stop_recording()` to control recording
programmatically; the Record button starts a new timestamped MP4 file each
time recording resumes. The host Python installation must include Tkinter.
