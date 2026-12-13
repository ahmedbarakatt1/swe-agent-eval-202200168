import ctypes,sys,subprocess as sp, pathlib,os,json,shutil
class Status(ctypes.Structure):
    _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(name,ctypes.c_ulonglong) for name in ('ram','free','commit','headroom','virt','virtfree','other')]
def resources():
    status=Status();status.length=ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):raise OSError('cannot assess Windows memory')
    mem=status.free//1048576;commit=status.headroom//1048576;disk=shutil.disk_usage('C:/').free//1048576
    gpu=int(sp.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).splitlines()[0])
    return dict(available_mib=mem,commit_headroom_mib=commit,gpu_free_mib=gpu,c_free_mib=disk)
def safe(r):return r['available_mib']>=2048 and r['commit_headroom_mib']>=4096 and r['gpu_free_mib']>=1536 and r['c_free_mib']>=8192
if __name__=='__main__':
    r=resources();print(json.dumps(r),flush=True)
    if not safe(r):raise SystemExit('Low headroom: defer inference until other workloads release memory. No apps closed.')
    print('Preflight passed; allocation still requires a live pilot.')
