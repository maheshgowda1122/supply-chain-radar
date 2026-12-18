# Learnings
One line per problem solved.

- Typing `install Homebrew` runs macOS's built-in `install` tool; Homebrew needs its official install script from brew.sh.
- Gauge levels (cm) can't be compared between stations: each gauge has its own zero point, so thresholds must be per gauge (Rust 78 cm is normal, Kaub 78 cm is low water).
- URLs with `&` are for the browser; in zsh, `&` is a shell operator and causes "parse error".
