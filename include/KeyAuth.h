#pragma once

namespace KeyAuth {

void Init();
bool IsAuthorized();
bool IsBusy();
bool IsTampered();
const char* GetStatusMessage();
const char* GetDeviceId();
const char* GetRemainingTimeText();
void Activate(const char* key);
void Logout();

} // namespace KeyAuth
