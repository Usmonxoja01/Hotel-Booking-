# Worksheet
**When you double-click an app, what might it need from the computer?** CPU time to run its instructions, memory to hold its data, and the operating system to open files, windows and the network.

| Moment | What the OS does | Seen in helper.py |
|--------|------------------|-------------------|
| Start | Creates a process (pid), loads the file into memory | `pid:` line |
| Run | Gives CPU time slices | `cpu used so far` |
| Save | System call to write a file | `lab_values.json` |
| End | Frees memory, records exit code | `exiting with code 0` |

*Label your work as simulated if you could not run the code on your device.*
