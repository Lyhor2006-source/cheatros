// Objective-C++/C++, ROS Hariki iOS v148, iOS arm64, proprietary engine.
#pragma once

namespace DeviceIdSpoofer {
bool install();
bool enabled_for_next_launch();
void set_enabled_for_next_launch(bool enabled);
bool active();
void rotate_for_next_launch();
const char* detected_idfv();
bool activate_now();
const char* status_message();
}
