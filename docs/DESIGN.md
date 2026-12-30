# HostStick design system

Open [`design-system.html`](design-system.html) in a browser to see every part. It loads the panel's own CSS and JS, so it is always up to date. The panel does not link to it.

| File | What is in it |
|---|---|
| `panel/css/tokens.css` | Every color, text size, distance and radius, light and dark |
| `panel/css/ui.css` | Page frame and shared parts |
| `panel/css/server.css`, `tools.css` | Layout of single screens |
| `panel/js/ui.js` | Shared parts as functions: buttons, states, dialogs, fields, the drive |
| `panel/js/api.js`, `store.js` | Requests to the backend, and the data all screens share |
| `panel/js/app.js` | Addresses, sidebar, refreshing, focus |
| `panel/js/*.js` | One file per screen |

There is no build step and nothing is loaded from the internet, except mod icons from Modrinth.

## The idea

HostStick lives on a drive, so the drive is on the screen. It is drawn to scale and shows what is really on it. Its lamp is lit while a server runs. That answers the question people have at the end of the evening: can I pull it out?

## Rules

1. **Green means running.** Not a button, not a link, not decoration.
2. **At most one ink button per view.** On the home page it is Stop and unplug, because that is the step people must not forget. All other buttons are tonal. Plain text buttons are for Cancel.
3. **A page says its name once.** No line above the title, no breadcrumb that repeats it.
4. **State is a shape and a word.** Filled square, hollow square, blinking square, diamond. Color only helps.
5. **No text below 13 px.** No capitals for style, no added letter spacing.
6. **Rows with a line between them.** A box only for something that acts as one unit, like the address with its copy button. Never a box in a box.
7. **Nothing moves unless you did something.** A refresh changes values, not layout. Focus and scroll stay where they were.
8. **Text says what is true.** If HostStick does not answer, the page says so and shows since when.
9. **Unsaved changes are never lost silently.** The save bar stays in view, and leaving the page asks.
10. **Losing data asks for confirmation.** Deleting a server asks for its name. Everything that can be undone just happens.
11. **"You can unplug the drive" is a promise.** It appears only after HostStick itself has stopped.
12. **The keyboard keeps its place.** After every action focus stays on the same control or goes to the page title. Touch targets are at least 44 px.

## Distance

| Token | Value | Use |
|---|---:|---|
| `--caption` | 4 | Title to its description |
| `--control` | 8 | Button to button, label to input |
| `--tile` | 12 | Heading to its content |
| `--panel` | 16 | Padding inside a unit |
| `--group` | 20 | Field to field, page head to tabs |
| `--section` | 32 (28 on phones) | Section to section |

Space grows with the boundary it crosses. A gap inside a group is always smaller than the gap around it.

## Type

Atkinson Hyperlegible Next and Mono (SIL Open Font License, see `panel/fonts/`), stored on the drive so the panel works offline. They were drawn to keep similar characters apart. People read server addresses to each other, so 0 and O must not look the same. Mono is for addresses, paths, commands and log lines only.

## Color

Light and dark are equal. The tint is the green plastic of a USB stick. The five drive colors appear in the stick only, always with a label. `design-system.html` checks the contrast of 25 pairs in the current theme: 4.5:1 for text, 3:1 for marks.

## Icons

20 px grid, 1.75 px stroke, square joints. Bare, never on a tile. Server icons and player heads are pixel art because the game's are. That is where the color on a page comes from.

## Adding a screen

Use the functions in `panel/js/ui.js`. If a part is missing, add it there, not in the screen. No raw color, size or radius outside `tokens.css`. Everything that comes from a server, a file or the internet goes through `HS.esc()` before it becomes HTML.
