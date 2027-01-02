#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace Obf {

constexpr std::uint64_t SplitMix64(std::uint64_t x) {
    x += 0x9E3779B97F4A7C15ULL;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ULL;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBULL;
    return x ^ (x >> 31);
}

constexpr std::uint8_t KeyByte(std::uint64_t key, std::size_t idx) {
    return static_cast<std::uint8_t>((key >> ((idx & 7u) * 8u)) & 0xFFu);
}

template <std::size_t N, std::uint64_t Key>
class ObfString {
public:
    constexpr ObfString(const char (&str)[N]) : data_{} {
        for (std::size_t i = 0; i < N; ++i) {
            data_[i] = static_cast<char>(
                static_cast<std::uint8_t>(str[i]) ^ KeyByte(Key, i) ^ static_cast<std::uint8_t>((i * 29u) & 0xFFu));
        }
    }

    class Decrypted {
    public:
        explicit Decrypted(const std::array<char, N>& enc) : buf_{} {
            for (std::size_t i = 0; i < N; ++i) {
                buf_[i] = static_cast<char>(
                    static_cast<std::uint8_t>(enc[i]) ^ KeyByte(Key, i) ^ static_cast<std::uint8_t>((i * 29u) & 0xFFu));
            }
        }
        ~Decrypted() {
            volatile char* p = buf_.data();
            for (std::size_t i = 0; i < N; ++i) {
                p[i] = 0;
            }
        }
        const char* c_str() const { return buf_.data(); }
        operator const char*() const { return buf_.data(); }

    private:
        std::array<char, N> buf_;
    };

    Decrypted decrypt() const { return Decrypted(data_); }

private:
    std::array<char, N> data_;
};

} // namespace Obf

#define OBF_STR(str)                                                                                                  \
    ([]() {                                                                                                           \
        constexpr std::uint64_t kObfKey = ::Obf::SplitMix64(                                                          \
            (static_cast<std::uint64_t>(__LINE__) << 32) ^                                                            \
            (static_cast<std::uint64_t>(__COUNTER__) << 16) ^                                                         \
            static_cast<std::uint64_t>(sizeof(str)) ^ 0xA7C35E1942D8F16BULL);                                         \
        constexpr ::Obf::ObfString<sizeof(str), kObfKey> enc(str);                                                    \
        return enc.decrypt();                                                                                         \
    }())
