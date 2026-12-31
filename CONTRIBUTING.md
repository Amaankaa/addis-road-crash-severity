# How to contribute (for beginners)

Everyone in the team pushes their own stage to GitHub from their own account through a **pull request**. Amanuel reviews each pull request and merges it into `main`. This keeps `main` always working, and each person's work is clearly theirs.

Words you will meet:

* **clone**: download the repository to your computer.
* **branch**: your own copy of the project where you can change files safely.
* **commit**: a saved snapshot of your changes with a message.
* **push**: upload your commits to GitHub.
* **pull request (PR)**: a request to add your branch to `main`, which others can review.

All commands are for **Windows PowerShell**.

## 1. One-time setup

1. **Accept the invitation.** Amanuel invites you as a collaborator. Open the email from GitHub (or `https://github.com/Amaankaa/addis-road-crash-severity/invitations`) and click *Accept invitation*.
2. **Install Git and Python 3.12** if they are missing (`git --version` and `py -3.12 --version` show whether they are installed):

   ```powershell
   winget install --id Git.Git -e
   winget install --id Python.Python.3.12 -e
   ```

   Close and re-open PowerShell afterwards.
3. **Clone the repository:**

   ```powershell
   cd $HOME\Documents
   git clone https://github.com/Amaankaa/addis-road-crash-severity.git
   cd addis-road-crash-severity
   ```

4. **Tell Git who you are** (your own name and your GitHub email; this only affects this repository):

   ```powershell
   git config user.name "Your Name"
   git config user.email "your-github-email@example.com"
   ```

5. **Create the Python environment:**

   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

## 2. For every task (one branch per person per day)

1. **Get the newest `main`:**

   ```powershell
   git checkout main
   git pull
   ```

2. **Create a branch named after yourself and the day**, for example `betty-oda-day1`, `siham-kassim-day2`:

   ```powershell
   git checkout -b betty-oda-day1
   ```

3. **Copy your handoff files into the repository** at the same paths. Your handoff folder mirrors the repository: `src\...` goes into `src\`, `tests\...` into `tests\`, `team\...` into `team\`, `reports\...` into `reports\`. Example:

   ```powershell
   $handoff = "$HOME\Downloads\01-betty-oda"
   Copy-Item "$handoff\src\*"     .\src\     -Force
   Copy-Item "$handoff\tests\*"   .\tests\   -Force
   Copy-Item "$handoff\team\*"    .\team\    -Force
   Copy-Item "$handoff\reports\*" .\reports\ -Recurse -Force
   ```

   (Your own `PUSH_STEPS.md` has the exact commands for your folder.)

4. **Run your stage and its tests** with the project's Python:

   ```powershell
   .venv\Scripts\python.exe -m src.data_acquisition        # use your own stage's module
   .venv\Scripts\python.exe -m pytest -q
   ```

5. **Check what changed:**

   ```powershell
   git status
   ```

   Only your own files should appear. Generated data files (`data\raw\*.csv`, `data\interim`, `data\processed`), `.venv`, `mlruns` and secrets must **not** appear. They are listed in `.gitignore` on purpose. If they appear, stop and ask Amanuel.

6. **Commit only your files:**

   ```powershell
   git add src/data_acquisition.py tests/test_data_acquisition.py team/betty-oda.md reports
   git status
   git commit -m "Day 1: data acquisition, validation and cleaning (Betty Oda)"
   ```

7. **Push your branch:**

   ```powershell
   git push -u origin betty-oda-day1
   ```

   The first time, a browser window may open so you can sign in to GitHub.
8. **Open a pull request into `main`.** In the browser, open the repository and click **Compare & pull request**, or use `gh pr create --base main --head betty-oda-day1 --title "..." --body "..."`. Write one or two sentences about what your stage does and how to run it.
9. **Wait for Amanuel's review.** He may merge it or ask for changes. To change something, edit the files, run the tests again, then `git add` the changed files, `git commit -m "Address review comments"` and `git push`. The pull request updates by itself.
10. **After the merge**, update your computer before your next task: `git checkout main` then `git pull`.

## 3. Rules

* **Never push directly to `main`.** Always use your branch and a pull request.
* **Commit only your own stage's files.** If you must change a shared file (`configs/config.yaml`, `src/utils.py`, `docs/stage_contracts.md`), say so in the pull request so the others know.
* **Do not commit data files, the virtual environment, MLflow runs or secrets** (passwords, tokens, API keys). Generated data is rebuilt by the pipeline.
* **Commit under your own name.** Do not commit for someone else.
* **Every number, table or chart in the report must come from code in this repository.** If a result is disappointing, report it honestly.
* **Write clear commit messages**, for example `Day 2: baseline and intermediate models (Siham Kassim)`.
* **Always run the project's Python:** `.venv\Scripts\python.exe`.

## 4. Common problems

| Problem | Fix |
|---|---|
| `403` or `Permission denied` when pushing | You have not accepted the invitation yet |
| `'git' is not recognized` | Install Git, then re-open PowerShell |
| `No module named ...` | You used `python` instead of `.venv\Scripts\python.exe` |
| A data file appears in `git status` | Do not add it; check that `.gitignore` is in your copy |
| Your branch is behind `main` | `git fetch origin` then `git merge origin/main` |
| You are unsure about anything | Ask Amanuel before you push |
