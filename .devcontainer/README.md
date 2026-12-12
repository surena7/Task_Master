# TaskMaster in GitHub Codespaces

The site starts by itself in this codespace. Its public link is in `live/current_link.txt`
and looks like `https://<codespace-name>-8000.app.github.dev`.

## Bring your own data (first time only)

Your database is not on GitHub (the repository is public). To use it here:

1. Drag `db.sqlite3` from your PC onto the file list on the left (replace the existing one).
2. In the terminal run:  `bash .devcontainer/start.sh`

Without this, the site starts with an empty database. Make an admin account with
`python manage.py createsuperuser` in the terminal.

## Good to know

- Anyone with the link can open the site while this codespace is running. Port 8000 is
  set to **Public** automatically; if it isn't, open the **PORTS** tab, right-click
  port 8000 and choose **Port Visibility → Public**.
- A codespace stops after a while when nobody uses it in the editor (visitors to the site
  don't count). Set the idle timeout to the maximum (240 minutes) at
  github.com/settings/codespaces. To bring it back: github.com → **Code → Codespaces** →
  open it again. The link stays the same; the data is kept.
- Free plan: about 60 hours a month. Stop the codespace when you don't need it:
  github.com/codespaces → **⋯ → Stop codespace**.
- Restart the site by hand: `bash .devcontainer/start.sh`. Its log is `live/server.log`.
