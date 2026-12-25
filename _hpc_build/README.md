Builder for a temporary, password-protected tracker page (unlisted; not part of the lab website).

`build.py` turns an export of the tracker's Google Sheet into one encrypted `index.html`, using `template.html`:

    python3 _hpc_build/build.py EXPORT_JSON PASSWORD hpc-<random>/index.html "25 December 2026"

Each new page goes in its own `hpc-<random>` folder at the top of the repository, and the previous `hpc-*` folder is deleted in the same commit.
Jekyll ignores this folder because its name starts with an underscore. No data and no password are stored here.
