#pragma once

#include <cstdint>

namespace KeyAuth {

void Init();
bool IsAuthorized();
bool IsBusy();
bool IsTampered();
bool HasSavedKey();
bool GetPayloadKey(std::uint8_t outKey[32]);
const char* GetStatusMessage();
const char* GetDeviceId();
const char* GetRemainingTimeText();
void Activate(const char* key);
void Logout();

} // namespace KeyAuth
