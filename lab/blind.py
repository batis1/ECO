"""No filesystem reads after initialization. Trusted broker provides only blind JSON on stdin."""
import ctypes
import errno
import json
import os
import platform
import sys

def restrict_fs():
    if platform.machine()!="x86_64" or sys.platform!="linux":
        raise RuntimeError("blinded worker requires Linux x86-64 with Landlock")
    libc=ctypes.CDLL(None,use_errno=True)
    # Empty allowlist, deny file reads, directory enumeration and execute.
    mask=ctypes.c_ulonglong(1|4|8)
    fd=libc.syscall(444,ctypes.byref(mask),ctypes.sizeof(mask),0)
    if fd<0 or libc.prctl(38,1,0,0,0) or libc.syscall(446,fd,0):
        raise OSError(ctypes.get_errno(),"Landlock unavailable; refusing unblinded run")
    os.close(fd)
    try:
        os.open("/etc/passwd",os.O_RDONLY)
    except PermissionError as e:
        assert e.errno==errno.EACCES
    else:
        raise RuntimeError("isolation failed")

def decide(f):
    if f["timeout"]==0: return "healthy"
    if f["early_dequeue"]>0: return "acknowledgment"
    if f["late_dequeue"]>0: return "worker"
    return "abstain"

if __name__=="__main__":
    restrict_fs()
    task=json.load(sys.stdin)
    if set(task)!={"case_id","counts"} or set(task["counts"])!={"timeout","early_dequeue","late_dequeue"}:
        raise ValueError("unexpected blind fields")
    verdict=decide(task["counts"])
    print(json.dumps({"case_id":task["case_id"],"ranks":[] if verdict=="abstain" else [verdict],
                      "reasoning":verdict,"model":"archive-triage/fixture-rule-v1"}))
