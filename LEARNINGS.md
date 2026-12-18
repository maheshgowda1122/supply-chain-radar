# Learnings
One line per problem solved.

- Typing `install Homebrew` runs macOS's built-in `install` tool; Homebrew needs its official install script from brew.sh.
- Gauge levels (cm) can't be compared between stations: each gauge has its own zero point, so thresholds must be per gauge (Rust 78 cm is normal, Kaub 78 cm is low water).
- URLs with `&` are for the browser; in zsh, `&` is a shell operator and causes "parse error".
- GDELT country codes are FIPS, not ISO: Germany = GM, Switzerland = SZ.
- GDELT's lastupdate.txt can list a file before it is uploaded (404). Fix: fall back to the previous 15-min file instead of failing.
