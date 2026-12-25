param([string]$out,[int]$max=90)
Add-Type -TypeDefinition @"
using System; using System.IO; using System.Runtime.InteropServices; using System.Threading;
[ComImport,Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IEnum { int E(int a,int b,out IntPtr c); int GetDefaultAudioEndpoint(int flow,int role,out IDev d); }
[ComImport,Guid("D666063F-1587-4E43-81F1-B948E807363F"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IDev { int Activate(ref Guid iid,int ctx,IntPtr p,[MarshalAs(UnmanagedType.IUnknown)] out object o); }
[ComImport,Guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IClient { int Initialize(int share,int flags,long dur,long per,IntPtr fmt,IntPtr sess); int GetBufferSize(out uint n); int GetStreamLatency(out long l); int GetCurrentPadding(out uint p); int IsFormatSupported(int s,IntPtr f,out IntPtr c); int GetMixFormat(out IntPtr f); int GetDevicePeriod(out long a,out long b); int Start(); int Stop(); int Reset(); int SetEventHandle(IntPtr h); int GetService(ref Guid iid,[MarshalAs(UnmanagedType.IUnknown)] out object o); }
[ComImport,Guid("C8ADBD64-E71E-48a0-A4DE-185C395CD317"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface ICap { int GetBuffer(out IntPtr d,out uint n,out uint fl,out ulong pos,out ulong qpc); int ReleaseBuffer(uint n); int GetNextPacketSize(out uint n); }
[ComImport,Guid("F294ACFC-3146-4483-A7BF-ADDCA7C260E2"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IRen { int GetBuffer(uint n,out IntPtr d); int ReleaseBuffer(uint n,uint fl); }
[ComImport,Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class Enumr {}
public class Loop {
  static void C(int h){ if(h<0) Marshal.ThrowExceptionForHR(h); }
  public static string Run(string path,string stop,int max){
    IDev d; C(((IEnum)new Enumr()).GetDefaultAudioEndpoint(0,0,out d));
    Guid ic=typeof(IClient).GUID, cc=typeof(ICap).GUID, rc=typeof(IRen).GUID; object o;
    C(d.Activate(ref ic,23,IntPtr.Zero,out o)); IClient r=(IClient)o; C(d.Activate(ref ic,23,IntPtr.Zero,out o)); IClient c=(IClient)o;
    IntPtr f; C(r.GetMixFormat(out f)); int ch=Marshal.ReadInt16(f,2), rate=Marshal.ReadInt32(f,4), al=Marshal.ReadInt16(f,12), bits=Marshal.ReadInt16(f,14), ex=Marshal.ReadInt16(f,16);
    C(r.Initialize(0,0,10000000,0,f,IntPtr.Zero)); C(c.Initialize(0,0x20000,10000000,0,f,IntPtr.Zero));
    C(r.GetService(ref rc,out o)); IRen ren=(IRen)o; C(c.GetService(ref cc,out o)); ICap cap=(ICap)o;
    uint size; C(r.GetBufferSize(out size)); IntPtr b; C(ren.GetBuffer(size,out b)); C(ren.ReleaseBuffer(size,2));
    C(c.Start()); C(r.Start()); string t0=null; long total=0; var pk=new System.Text.StringBuilder(); DateTime end=DateTime.UtcNow.AddSeconds(max);
    using(var w=new BinaryWriter(File.Create(path))){
      byte[] fmt=new byte[18+ex]; Marshal.Copy(f,fmt,0,fmt.Length);
      w.Write(new char[]{'R','I','F','F'}); w.Write(0); w.Write(new char[]{'W','A','V','E','f','m','t',' '}); w.Write(fmt.Length); w.Write(fmt); w.Write(new char[]{'d','a','t','a'}); long at=w.BaseStream.Position; w.Write(0);
      File.WriteAllText(path+".ready","x");
      while(DateTime.UtcNow<end && !File.Exists(stop)){
        uint pad; r.GetCurrentPadding(out pad); if(size-pad>0){ if(ren.GetBuffer(size-pad,out b)>=0) ren.ReleaseBuffer(size-pad,2); }
        uint n; cap.GetNextPacketSize(out n);
        while(n>0){ uint k,fl; ulong p,q; IntPtr data; if(cap.GetBuffer(out data,out k,out fl,out p,out q)<0) break; if(t0==null) t0=DateTime.UtcNow.AddSeconds(-(double)k/rate).ToString("o");
          byte[] buf=new byte[k*al]; if((fl&2)==0) Marshal.Copy(data,buf,0,buf.Length); w.Write(buf); total+=buf.Length; pk.Append(q).Append(" ").Append(k).Append(" ").Append(fl).Append("\n"); cap.ReleaseBuffer(k); cap.GetNextPacketSize(out n); }
        Thread.Sleep(10); }
      w.Seek((int)at,SeekOrigin.Begin); w.Write((int)total); w.Seek(4,SeekOrigin.Begin); w.Write((int)(at+total-4)); }
    File.WriteAllText(path+".packets",pk.ToString()); c.Stop(); r.Stop(); return t0+" rate "+rate+" ch "+ch+" bits "+bits+" sec "+(double)total/al/rate; }
}
"@
$r=try{[Loop]::Run($out,"$out.stop",$max)}catch{"ERR $($_.Exception.ToString())"}
Set-Content "$out.txt" $r
