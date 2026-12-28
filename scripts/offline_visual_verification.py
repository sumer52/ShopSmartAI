"""Linux-only local verification wrapper. Denies new sockets and connections
with a kernel seccomp filter before ONNX import; fails closed if unavailable.
Used only for isolated, already-downloaded public photo/model verification.
"""
import ctypes,ctypes.util,errno,os,runpy,socket,sys
def deny_network():
 libpath=ctypes.util.find_library('seccomp')
 if not libpath:raise RuntimeError('libseccomp unavailable; do not run the isolated test')
 lib=ctypes.CDLL(libpath,use_errno=True)
 lib.seccomp_init.argtypes=[ctypes.c_uint32];lib.seccomp_init.restype=ctypes.c_void_p
 lib.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p];lib.seccomp_syscall_resolve_name.restype=ctypes.c_int
 lib.seccomp_rule_add.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint]
 lib.seccomp_load.argtypes=[ctypes.c_void_p];lib.seccomp_release.argtypes=[ctypes.c_void_p]
 ctx=lib.seccomp_init(0x7fff0000)
 if not ctx:raise RuntimeError('Cannot initialize seccomp')
 try:
  for name in (b'socket',b'connect'):
   num=lib.seccomp_syscall_resolve_name(name)
   if num<0 or lib.seccomp_rule_add(ctx,0x00050000|errno.EPERM,num,0)!=0:raise RuntimeError('Cannot install network denial rule')
  if lib.seccomp_load(ctx)!=0:raise RuntimeError('Cannot enforce network denial')
 finally:lib.seccomp_release(ctx)
 # Fail closed: must actually be blocked. Existing stdio only; no internet sockets.
 try:
  with socket.socket(socket.AF_INET,socket.SOCK_STREAM):pass
 except PermissionError:print('Kernel network guard verified: AF_INET socket creation denied',flush=True)
 else:raise RuntimeError('Network guard did not deny socket creation')
def main():
 if sys.platform!='linux':raise SystemExit('Linux kernel isolation required')
 if len(sys.argv)<2 or sys.argv[1] not in ('scripts.build_visual_index','scripts.verify_v34_media'):raise SystemExit('Choose approved local index builder or verifier')
 if os.getenv('DATABASE_URL') or not os.getenv('SQLITE_FILE'):raise SystemExit('Use an isolated SQLite catalog, never hosted DB')
 for key in ('GROQ_API_KEY','TAVILY_API_KEY','OPENAI_API_KEY','HF_TOKEN','NEON_API_KEY'):os.environ.pop(key,None)
 deny_network()
 module=sys.argv[1];sys.argv=[module,*sys.argv[2:]];runpy.run_module(module,run_name='__main__')
if __name__=='__main__':main()
