#pragma once
// DeathLink amnesty (ADR-008 addendum, DL4): the number of the player's own counted deaths needed to send ONE DeathLink.
// Threshold 1 (also a missing slot_data key) = every death sends. Threshold 3: deaths 1 and 2 are held, death 3 sends and the
// count resets. The count is persisted per seed + slot (file haloap_amnesty_<hash>.txt next to the pending file, same hash as
// PendingFileName) and resets only on a send. A death counts only if it would have been sent otherwise (the caller applies the
// option / offline / cooldown filters first; the DLL already dropped scripted and echo deaths). Pure C++20, NOT thread-safe:
// the owner locks.
#include <string>

namespace haloap {

    constexpr int kAmnestyMin = 1;
    constexpr int kAmnestyMax = 20;

    // "haloap_amnesty_<16 hex>.txt" (same seed + slot hash as PendingFileName).
    std::string AmnestyFileName(const std::string& seed, const std::string& slot);

    // slot_data value -> threshold: clamped to 1..20; anything not a positive number reads as 1.
    int ClampAmnesty(long long raw);

    class AmnestyCounter {
    public:
        explicit AmnestyCounter(std::string path = {});

        // Switches to this seed's file (loads the saved count) and sets the threshold. Same path again keeps the in-memory count.
        void Bind(const std::string& path, int threshold);

        struct Result {
            bool send{ true };   // this death sends a DeathLink (the count was reset)
            int count{ 1 };      // the count after this death (0 after a send is reported as `threshold`, see `of`)
            int of{ 1 };         // the threshold
        };
        // One counted death. With threshold 1 this is a plain send and writes nothing.
        Result OnCountedDeath();

        int Threshold() const { return m_threshold; }
        int Count() const { return m_count; }
        const std::string& Path() const { return m_path; }
        bool Save() const;   // atomic (temp + rename); false if it could not be written

    private:
        void Load();
        std::string m_path;
        int m_threshold{ 1 };
        int m_count{ 0 };
    };

}  // namespace haloap
