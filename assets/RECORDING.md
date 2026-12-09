# Recording `demo.gif` and Screenshots

No terminal recorder (`vhs`, `asciinema`, `agg`, `ttygif`) was installed in the build environment, so follow these steps to re-record `assets/demo.gif` and `assets/preview1.png` / `assets/preview2.png`:

## Prerequisites
- Install [VHS](https://github.com/charmbracelet/vhs) (or `asciinema` + `agg`).
- Use a TrueColor terminal (Kitty, Ghostty, WezTerm, or Alacritty) at `132x40`.

## Record `assets/demo.gif` with VHS
Create a `demo.tape` and run `vhs demo.tape`:

```tape
Output assets/demo.gif
Set Shell "bash"
Set FontSize 14
Set Width 1400
Set Height 820
Set Theme "TokyoNight"

Type "./bin/viframe"
Enter
Sleep 1.5s
Type ":components"
Enter
Sleep 1.5s
Type "j"
Sleep 300ms
Type "j"
Sleep 300ms
Type "i"
Type "latest anime this month"
Enter
Sleep 3s
Type "i"
Type "only top 3"
Enter
Sleep 1.5s
Type "u"
Sleep 1s
Type "q"
```

## Capture `assets/preview1.png` and `assets/preview2.png`
1. Launch `./bin/viframe` in a 132x40 terminal, run `:components`, and capture `assets/preview1.png`.
2. Run `./bin/viframe --demo` (or query `"latest anime this month"`) and capture `assets/preview2.png`.
