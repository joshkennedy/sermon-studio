# Sermon Studio design

Sermon Studio turns a church recording into a podcast episode. The person using it is often a volunteer who does this once a week, right after a service. Every screen should be understood without having been learned.

The interface lives in `app/`. Its colors and themes are in `app/look.blood`, its type and shared controls in `app/theme.blood`, and its artwork in `app/sky.blood`.

## Principles

1. **One job per screen.** Bring in a recording, trim it, check the notes, send it out. Each screen has one primary button, and it names what happens next.
2. **One light.** A theme is a landscape, and the audio in an episode is drawn in the colors of that landscape. Audio that was cut is gray. The accent is taken from the same sky and marks only the current tab, the caret and what needs attention. Buttons, text and surfaces stay neutral in every theme.
3. **The app does the work, the person decides.** It finds the sermon, levels it and drafts the notes. Every result can be changed by hand, and nothing a person wrote is replaced without asking.
4. **Say what is true.** Progress, prices, sizes and errors use real values and plain words. An action that cannot run says what is missing, and leads there.
5. **Light and quick.** Native drawing, no web view, no idle work. Motion only follows the hand or reports progress, and it stops when Reduce Motion is on.

## Color

Every theme uses one of two neutral sets and adds its own accent (`ember`) and audio ramp (`dawn`).

| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| `outer` | `#F4F4F1` | `#0A0A0B` | The window, behind the sidebar and around the panel |
| `paper` | `#FFFFFF` | `#131315` | The panel |
| `card` | `#FFFFFF` | `#19191C` | Boxes and fields on the panel |
| `hover` | `#F6F6F4` | `#1D1D20` | A row under the pointer |
| `well` | `#EDEDEA` | `#26262A` | The current sidebar row, quiet labels, disabled buttons |
| `line` | `#E4E4E0` | `#2A2A2F` | Hairlines and borders |
| `ink` | `#16233A` | `#F2EFEA` | Main text and icons |
| `soft` | `#545E70` | `#B6B2AC` | Supporting text |
| `faint` | `#697283` | `#96928C` | Times, hints, quiet status |
| `rest` | `#CDD0D5` | `#46464D` | Audio that is not in the episode |
| `primary` | `#16263F` | `#F2EFEA` | The primary button, toggles, handles |

Text keeps at least 4.5:1 against its surface in every theme. Color is never the only signal: a cut line is also outside the bar beside the transcript, and a status is also a word.

## Themes

| Theme | Set | Landscape |
| --- | --- | --- |
| Match system | Both | First light by day, Vespers by night |
| First light | Light | Coral hills under a morning sun |
| Olive grove | Light | Green hills under a low sun |
| Vespers | Dark | A violet horizon with the last light under it |
| Ember | Dark | A blue evening with fire on the horizon |
| Still waters | Dark | A pale moon setting into calm water |
| Plain light, Plain dark | Each | None |

A landscape is square dots on a 4 point grid, placed by an ordered dither, so tones mix by density. `app/sky.blood` draws it from numbers at the size it is shown.

- It fills the panel when there is little else to see: an empty library, or a recording being worked on.
- It is a band behind the head of the first screen and of the pages beside it, where it ends above the cards, and a strip behind the bar of a recording.
- It never sits behind words. Bands and strips stay clear on the left, where the words are, and end before the content below.
- The theme is changed in Settings, which shows each one as a piece of its landscape.

The app icon is an open book drawn from two groups of sound levels, over the Vespers sky in pixels.

## Type

The system face, in three weights of emphasis: regular for reading, medium for controls, semibold for titles.

| Name | Size and line | Use |
| --- | --- | --- |
| Display | 32 / 38 semibold | The first screen's headline |
| Title | 22 / 28 semibold | An episode's title, the current stage of work |
| Heading | 15 / 20 semibold | A section or card |
| Writing | 15 / 24 regular | Notes |
| Body | 14 / 21 regular | Everything else that is read |
| Label | 13 / 18 medium | Controls and row names |
| Small | 12 / 17 regular | Dates, times, hints |

Times use tabular figures so they do not shift while they change.

## Layout

- The window opens at 1280 by 840 and goes down to 1234 by 768. A 240 point sidebar sits on the window. Everything else sits in one rounded panel with a 10 point margin.
- The sidebar holds what is useful from anywhere: search, the recordings, Bumpers and cover, Note style, recordings still to finish, each series and Settings.
- What shapes an episode has its own page in the sidebar. Settings holds only what is set once for the app: its theme, the podcast account and the models.
- Every page opened from the sidebar has its name and purpose in the same place. Opened from a recording, it leads back to that recording.
- Content on the panel keeps to one 944 point column. In Settings the name of each group sits beside its 680 point card.
- The bar above a recording says where you are on the left and holds the next action on the right. The three steps are tabs under it.
- Recordings are single lines with aligned columns: shape, name, speaker, length, status, day. Only a status that asks for something has a tinted label. The rest are plain words.
- Gaps are 16 between cards, 24 to 32 inside them.
- One field everywhere: white or card colored, a 9 point radius, a thin outline that turns dark while it has the cursor, words 12 points in. Its name sits above it, with "Optional" beside the name when it can stay empty. Search and the link field have a symbol inside instead of a name. A writing area is the same field, taller.
- Fields on a form share two equal columns, 12 points apart, and no field changes size when someone starts typing.
- The current choice among pictures has an outline in the accent.
- The panel and cards have a 14 point radius. Buttons and labels are capsules, so a rounded rectangle always means a field. Every control is 34 points tall.
- Speaker, series and scripture are optional. Speaker and series offer earlier answers in a short list under the field while someone types, and all three close the published notes.
- A list that continues below its edge fades out there. It never ends on half a line.
- A value and the small steps that change it share one field, such as the date and its weeks.
- A recording is deleted from its row, where the trash takes the place of the date under the pointer, or from the bar above it. The app asks first, says what stays online, and moves the files to the Trash. Cancel has the focus.
- Publishing asks once too, and names the podcast. Export does not ask, since nothing leaves the computer.
- Depth comes from hairlines. Only something that floats, such as a notice or a question, has a shadow.

## Icons

SF Symbols on macOS, at the weight of the text beside them. An icon stands alone only when it is familiar (search, settings, play, back) and always carries an accessible name, which also shows when the pointer rests on it.

## App icon

A cream symbol on a square of 52 by 52 cells, over a sky set in the same dither as the landscapes. `app/badge.blood` draws every pair of its eight symbols and eight skies, and someone picks one of each in Settings. `Icon.swift` draws the pair the app comes with, a church window at dusk, for the bundle. The two must match.

## Words

- Sentence case. Verbs on buttons, with an ellipsis when the app asks before it acts. No exclamation marks.
- Say "recording" for what came in, "episode" for what goes out, "draft" for an episode that is not out yet, "trim" for the cut, "notes" for the title and description.
- An error says what happened and what to do next.

## Keyboard and access

Everything works from the keyboard: arrows move a focused edge, space plays, Escape goes back. Every control has a name, and headings, switches and progress are announced as what they are.
