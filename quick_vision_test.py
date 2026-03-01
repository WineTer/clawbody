#!/usr/bin/env python
"""Quick vision test with camera"""

import sys
sys.path.insert(0, 'src')

from reachy_mini import ReachyMini
from reachy_mini_openclaw.camera_worker import CameraWorker
from reachy_mini_openclaw.vision.processors import VisionProcessor, VisionConfig
from reachy_mini_openclaw.config import config
import time

print('=== Quick Vision Test ===\n')

# Connect
print('1. Connecting...')
robot = ReachyMini()
print(f'   OK: {robot.client.get_status()["robot_name"]}')

# Camera
print('\n2. Starting camera...')
camera_worker = CameraWorker(reachy_mini=robot, head_tracker=None)
camera_worker.start()

# Get frame
print('\n3. Getting frame...')
for i in range(5):
    frame = camera_worker.get_latest_frame()
    if frame is not None:
        print(f'   OK: {frame.shape}')
        break
    time.sleep(0.5)

# Vision (will use cached model)
print('\n4. Loading vision model...')
vision_config = VisionConfig(
    model_path=config.LOCAL_VISION_MODEL,
    device_preference=config.VISION_DEVICE,
    hf_home=config.HF_HOME,
)
processor = VisionProcessor(vision_config)
processor.initialize()
print(f'   OK: {processor.device}')

# Process
print('\n5. Processing...')
result = processor.process_image(frame, 'What do you see?')
print(f'   Result: {result[:100]}...')

print('\nDone!')
