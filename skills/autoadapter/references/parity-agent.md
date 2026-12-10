# Parity agent

Read this if the design row "Published results" names something other than an agent that Harbor has.

## The original's own agent or method

If the published numbers come from the original's own loop (it builds prompts over several turns, parses replies, calls tools, or searches), that loop is part of what the original measures. So the parity agent is that code.

1. Copy the code as a custom agent in `src/<adapter>/`. Change two things: the model call (the parity model through the gateway) and the way its commands reach the sandbox. Its quirks stay.
2. Give it the raw item, so that it builds its prompts as in the original.
3. The original side is the original as published, at the pinned commit. A fork is necessary only if the original's options cannot set the model.
4. For 3 tasks, compare the first request of the copy with the first request of the original. The two requests must be equal.
5. Run one standard Harbor agent on the Harbor side too, so that people can use the dataset without the custom agent. Give it the original's tools as commands in the sandbox or as a tool server. Give it an `instruction.md` in which only the tool interface differs from the original prompt. If one dataset cannot serve both agents, make a variant for each agent. This run is an additional result (`SKILL.md`, "Parity").

## A standard agent, added to the original

If the original only calls a model, or scores what the systems of other people produce (through a plug-in point or an answer file), it has no agent to copy. A standard agent then runs on both sides. Guide Step 4 ("Agent implementation scenarios") says:

> **Scenario 2: LLM-based, no compatible agents.** Fork the original benchmark, implement a Harbor-compatible agent there, and document it in the fork's README.

"There" is the original's own code (`SKILL.md`, "Parity", Independence).

1. Find where an answer enters the original: the function that calls the model, a plug-in class for systems or solvers, or the input file of the scorer. Search for provider, backend, handler, solver and model classes, also in folders that the paper links. If one of them already runs a command-line agent, start from it.
2. Choose a Harbor built-in agent that is a program of its own and that can use the parity model through the gateway. Before you build more, send one request through it on each side. An agent can need an API form that the gateway does not have.
3. Fork the original. Add the agent at the place of step 1, as one more backend or solver, in the way that the original adds its own. It takes the input that the original builds for its solver (the rendered prompt, plus the line that says where the answer goes), runs the agent, and gives back what the original's next step reads. The agent runs where the original runs its solver: the backend starts the agent's own command line as a subprocess, in a new empty folder on the machine where the original runs (`SKILL.md`, "Parity"), and reads the answer from that folder. If the original runs the model in a loop that steps tools, a service or a simulated user, the agent acts through that loop, and the Harbor task offers the same interface with the same observations, actions and limits. The original's files stay as they are (`SKILL.md`, "Parity", Independence). Nothing from the adapter or from Harbor runs in the fork.
4. If the original has no runner (only a scorer, or code on a data card), write a small runner from what is published. This runner writes the input file of the scorer.
5. For 5 tasks, compare the text that the agent gets on the original side with `instruction.md`. The two texts must be equal.

The fork then differs from the original in one layer. `added_agents` is `["None"]`, because the agent is a Harbor built-in. Its shape (names in angle brackets are the original's or the agent's):

```
<new file>: class AgentSolver(<the original's solver base class>)
    <the method that the original's runner calls>(prompt, ...):
        folder = a new empty temporary folder
        run <the agent's command line> in folder, as a subprocess, with the prompt and the answer line,
            the model endpoint and key, and the time limit
        return the answer from folder, in the form that the runner's next step reads
<the place where the original registers its solvers>: one more entry for AgentSolver
README of the fork: install the agent as its docs say; run <the original's run command> with this solver,
    then <the original's scoring command>
```
