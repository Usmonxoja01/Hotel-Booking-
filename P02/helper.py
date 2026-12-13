"""A small helper process: follow it from start to end. It saves synthetic lab values."""
import json
import os
import time

print("pid:", os.getpid(), " parent pid:", os.getppid())
values = [round(20 + i * 0.5, 1) for i in range(5)]        # memory: a list lives in RAM while we run
for v in values:
    t = time.process_time()
    sum(i * i for i in range(200000))                        # CPU time: the OS gives us slices of the CPU
    print(f"measured {v}, cpu used so far {time.process_time():.3f}s")
with open("lab_values.json", "w") as f:                       # the OS writes to disk for us (a system call)
    json.dump(values, f)
print("saved lab_values.json, exiting with code 0")          # the process ends, its memory is returned
