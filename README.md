# Wix template asset review for Claude Code

Checks every image and SVG in a Wix template against the Wix Media Assets Guide, shows them on a review page with the fixes already made, and gives you the ones you keep as a ZIP.

## Install

In Claude Code:

```
/plugin marketplace add gile-boop/wix-template-review
/plugin install wix-media@wix-template-review
```

Then:

1. **Turn on auto-update** (it's off by default for marketplaces outside Anthropic's): run `/plugin` → **Marketplaces** → `wix-template-review` → **Enable auto-update**.
2. Restart Claude Code.

The plugin is installed on your computer, not in a Claude workspace, so it stays when you switch workspaces.

**Needs:** macOS or Linux (Windows: inside WSL), internet access, Node.js 22+ with npm, curl, and either uv or Python 3.10+. Claude sets up the rest in your project folder the first time.

## Use

1. Open Claude Code in your design project folder.
2. Type `/wix-media:audit` followed by the template's viewer link (an editor link works too).
3. Open the review page Claude gives you. Every fix is already made and ticked, grouped by problem: too small, wrong file type, wrong DPI, wrong artboard. Click an image to see it large and drag the slider to compare before and after.
4. Untick what you don't want and rename files if you like. Your choices are saved.
5. Press **Download**. You get a ZIP with every ticked file, ready to swap in the Wix editor.

**Needs you**, at the top, lists the few problems Claude can't fix by itself, with what to do. For those, or for any other change, press **Ask Claude**, say what you want and send. The request goes to the chat that made the page, and the reply shows up in the page's comments. Keep that chat available: if Claude can't be reached, the page lets you copy the request instead.

After you swap in a fixed SVG, resize its element in the editor: the art now has its border.

Every fixed SVG has passed Wix's upload check (the one behind the Wix SVG QA tool). A DPI fix changes only the tag in the file, never the picture.

## Updates

- **With auto-update on:** Claude Code installs new versions in the background. They apply after `/reload-plugins` or on your next launch.
- **By hand:** run both commands, then `/reload-plugins`:

```
claude plugin marketplace update wix-template-review
```

```
claude plugin update wix-media@wix-template-review
```

## Questions

Ask whoever shared this link with you. This repo holds only the built plugin; please don't send pull requests.
