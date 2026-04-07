# RL Environment for Program Debugging (Breakpoint-Driven PDB Simulation)

---

# 1. Objective

Design a Reinforcement Learning environment where an agent learns to **debug Python programs** by interacting through **PDB-like commands**. I also want you to create a UI to interact with the app. 

The agent must:

* Navigate program execution
* Reason about function behavior
* Strategically place breakpoints
* **Submit the correct bug location (line or function)**

---

# 2. Inputs to the Environment

### Schema

```
Input = {
  "file_path": str,
  "entry_point": str,
  "bug_location": line_number
}
```

---

### Explanation

* **file_path**: Path to Python file to debug
* **entry_point**: Function where execution starts
* **bug_location**: Line number for where the bug is (hidden from agent)

---

# 3. State (Hidden from Agent)

## 3.1 Definition

The state is a **structured representation of the program** derived from AST, enhanced with **bug propagation**.

---

## 3.2 Function Node Schema

```
FunctionNode = {
  "name": str,
  "source": str,
  "docstring": str,
  "calls": list[str],
  "callers": list[str],
  "start_line": int,
  "end_line": int,
  "in_error_trace": bool
}
```

---

## 3.3 Full State Schema

```
State = {
  "functions": dict[str, FunctionNode],
  "entry_point": str,
  "bug_location": line_number
}
```

---

## 3.4 Example State

```
{
  "functions": {
    "bug": {
      "name": "bug",
      "calls": [],
      "callers": ["foo"],
      "start_line": 1,
      "end_line": 2,
      "in_error_trace": True
    },
    "foo": {
      "name": "foo",
      "calls": ["bug"],
      "callers": ["main"],
      "start_line": 4,
      "end_line": 5,
      "in_error_trace": True
    },
    "main": {
      "name": "main",
      "calls": ["foo"],
      "callers": [],
      "start_line": 7,
      "end_line": 8,
      "in_error_trace": True
    }
  }
}
```

---

## 3.5 What Each Field Does

* **name** → Identifier of function
* **source** → Raw code of function (not shown to agent directly)
* **docstring** → Semantic description of function
* **calls** → Functions invoked inside this function
* **callers** → Reverse edges (who calls this function)
* **start_line / end_line** → Boundaries in file
* **in_error_trace** → Whether function lies on path to bug

---

## 3.6 Bug Propagation Logic

* Identify buggy function
* Mark it as `in_error_trace = True`
* Propagate upward through `callers`

---

### Purpose

* Provides **ground-truth supervision signal**
* Used for **reward shaping**
* Not visible to agent

---

# 4. Code Representation (Visible to Agent)

## 4.1 Numbered Code Format

All code shown to agent must include **line numbers**.

---

## Example

```
4. def foo(x):
5.     return bug(x)
```

---

## Purpose

* Enables breakpoint placement
* Aligns execution with code
* Removes ambiguity in line references

---

# 5. Execution Model

## 5.1 Core Principle

* Execution is **continuous**
* It does NOT pause automatically

---

## 5.2 Execution Pauses Only When

* Breakpoint is hit
* Agent issues:

  * step
  * next
  * return

---

## 5.3 Runtime State (Internal)

```
RuntimeState = {
  "current_function": str,
  "current_line": int,
  "call_stack": list[str],
  "locals": dict,
  "globals": dict,
  "stdout": str
}
```

---

## What Each Field Does

* **current_function** → Where execution is currently
* **current_line** → Exact line being executed
* **call_stack** → Active function call hierarchy
* **locals / globals** → Variable context
* **stdout** → Captured program output

---

# 6. Observation (Visible to Agent)

## 6.1 Observation Schema

```
Observation = {
  "current_function": {
    "name": str,
    "numbered_source": str,
    "docstring": str,
    "start_line": int,
    "end_line": int
  },
  "current_line_number": int,
  "called_functions_docstrings": dict[str, str],
  "current_breakpoints": list[int],
  "last_action_output": str,
  "stdout": str,
  "stderr": str
}
```

---

## 6.2 Example Observation

```
{
  "current_function": {
    "name": "foo",
    "numbered_source": "4. def foo(x):\n5.     return bug(x)",
    "docstring": "Calls bug function",
    "start_line": 4,
    "end_line": 5
  },
  "current_line_number": 5,
  "called_functions_docstrings": {
    "bug": "Divides input by zero"
  },
  "current_breakpoints": [2, 5],
  "last_action_output": "Stepped to line 5",
  "stdout": "hello\n hi\n",
  "stderr": ""
}
```

---

## 6.3 What Each Field Does

### current_function

* Full context of active function
* Includes numbered code for breakpoint selection

---

### current_line_number

* Exact execution position
* Aligns with numbered source

---

### called_functions_docstrings

* Provides semantic hints
* Helps agent reason without seeing full code

---

### current_breakpoints

* Tracks all active breakpoints
* Helps agent plan execution control

---

### last_action_output

* Feedback from previous action
* Examples:

  * variable values
  * step transitions
  * errors
### stdout
Stdout of the current program till now

### stderr
Stderr of the current program till now

If a code result in an exception after running I want that to be visible to the agent in the stderr field. 
---

# 7. Action Space

## 7.1 Action Schema

```
Action = str
```

---

## 7.2 Allowed Actions

```
{
  "step",
  "next",
  "continue",
  "break <line_number>",
  "remove_break <line_numbers>",
  "print <var>",
  "return",
  "restart",
  "submit <function | line>"
}
```

---

## 7.3 What Each Action Does

### step

* Move execution into next line or function call

---

### next

* Move execution within current function (skip stepping into calls)

---

### continue

* Run until next breakpoint

---

### break

* Add breakpoint at specific line

---

### remove_break

* Remove one or multiple breakpoints

---

### print

* Inspect variable value

---

### return

* Exit current function and return to caller

---

### restart

* Restart program execution from entry point
* Reset runtime state
* ❗ Keep existing breakpoints

---

### submit

* Predict bug location
* Ends episode

---

# 8. Reward Structure

## 8.1 Positive Rewards

```
+0.1 for entering function in error trace. I want this reward to be only awarded when you step into a function in the error trace when you go out of the function either by using return or by going upon the end of child function then this reward shouldn't be awarded. This reward should only be given when you go into a function by calling step
+10.0  correct submission
0 for removing debug pointers
```

---

## 8.2 Negative Rewards

```
-0.1  each action for which the reward is not explicitly defined like continue, next, step
-5.0   incorrect submission
-0.2 incorrect action. Agent performs an action which is not allowed or which is not valid.
-10.0 The program completes without the discovery of the bug
```

---

# 9. Episode Lifecycle

## 9.1 Start

* Load program
* Initialize debugger
* Begin execution

---

## 9.2 Interaction Flow

```
1. Observe current function
2. Set breakpoint using line numbers
3. Continue execution
4. Inspect/step as needed
5. Submit bug location
```

---

## 9.3 Termination

* submit action
* program ends
* max steps reached

---

# 10. Breakpoint System

## 10.1 Schema

```
Breakpoints = set[int]
```

---

## 10.2 Behavior

* Add via `break`
* Remove via `remove_break`
* Persist across `restart`
* Cleared only on environment reset

---

# 11. Key Design Principles

## 11.1 Realistic Debugging

* No auto stepping
* Breakpoint-driven control

---

## 11.2 Partial Observability

* Agent sees only local context
* Must infer global structure

---

## 11.3 Structured Reasoning

Agent must combine:

* Code understanding
* Execution tracing
* Strategic control

---

# 12. UI
Implement a Gradio UI which looks which has the following components. I want the UI to be simple and visally appealing. 
1. All available action for the agent to perform
2. A input box where the user can give path to the python file and a code editor where the user can write the code to run on. If a path is provided read that path and add the code to the code editor box
3. Other inputs that are required for the environment
4. A box to show the current observation
5. I want the current code to be displayed line by line so it is easier to bisualize. Color the current line with red highlight. It will be good if you can show the debug lines with a dot if they are in the current context. Show other things like reward and status in a smaller box too. 
6. A box to type the action and then option to send that action to be performed

# 13. Summary

This environment models debugging as:

* A **sequential decision-making problem**
* With **structured hidden state (AST + bug propagation)**
* And **localized observations**
* Controlled through **PDB-like actions**

The agent learns to:

* Navigate execution
* Identify faulty paths
* Efficiently locate bugs

---
