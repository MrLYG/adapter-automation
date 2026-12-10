# Oracle

Read this if a task has no reference, if a reference cannot get the full reward, or if an item seems broken (the issue tracker names it, or you find it).

The oracle shows that each task can be solved and scored. It gives its answer in the same form as an agent (a file, the state of the work folder or of a service). Its answer goes through the same `test.sh`, so that the oracle tests the verifier that agents meet.

## A reference does not get the full score, or an item seems broken

Run each such task again. Find the cause in the code and the data. Check a report against the source that it names. Take the first kind of cause that fits.

1. Your environment. The reference passes in the original's own environment and fails in yours. A tool, a plugin or an install is missing, or a limit of the scorer was set for the authors' machine (a timeout for each test, a number of workers). Repair the environment, or raise only the limit that the reference needs. Do this on both parity sides, through the original's options and environment, and list the change in Notes & Caveats. The tests and their lists stay as they are.
2. The design of the original: the score has no fixed maximum, the answer format cannot hold some reference values, or the result depends on a measurement. The reference data, the scorer with its limits, and the tasks stay as they are, because a changed reference or scorer is a changed benchmark. In the README, report the oracle reward of each task below 1 with its cause. Reviewers accept an oracle result below 100 % that is explained. If the result depends on a measurement, run the oracle several times. For each failing task, say whether the cause is the reference or noise.
3. A defect of the original: the code or the data does not do what the authors describe. Examples: the reference cannot pass; the reference is not a correct answer; the result of a task changes between runs for a reason other than the answer; any answer passes. Guide Step 3 ("Broken oracles in the original benchmark") says:

   > If a fix is straightforward, propose it on the original fork and upstream repo as a GitHub Issue or PR, then document the fix clearly in the adapter README. This is more robust and transparent than patching on the Harbor side. For tasks that cannot be reliably fixed or verified, document them and exclude them from the dataset.

   A fix is straightforward when a source other than your own judgment shows the correct form: the original's code, the authors' description, or the source of the item. Examples are a plain error in the scoring code, an item text that differs from its source, and an answer key in a form that the scorer cannot read. If only your own judgment says that a reference is wrong, you cannot verify a fix.
   - Straightforward fix: make the fix in the adapter, and describe it in the README. The original side keeps the item as published, so parity leaves this task out (`SKILL.md`, "Parity task set").
   - All other defects: describe each task and its defect in the README, and exclude the task from the dataset.

   Treat all tasks with the same defect in the same way. In this experiment, do not open the issue or the pull request. List each fix and each exclusion in `REPORT.md`. The person opens them.

## Some tasks have no reference

Keep these tasks. Show with a recorded agent run that each of them runs and is scored. Make an oracle config for the tasks that have a reference. List the others in Notes & Caveats.

## No task has a reference

First look for a reference that you can derive: from the reference data, from the state of the scorer, or with a cheap search. If you cannot derive one, the person decides in Round 2. The choices are oracles that you build, or no oracle (a placeholder `solve.sh`, a note in the README, and a recorded agent run that shows that the tasks run and are scored).
