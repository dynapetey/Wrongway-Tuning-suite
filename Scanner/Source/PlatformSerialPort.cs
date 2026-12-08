using PcmHacking;
using System.IO.Ports;
namespace WrongWay;
public sealed class LinuxSerialPort : IPort
{
 readonly string name; readonly PosixSerialPort? linux; SerialPort? windows;
 public LinuxSerialPort(string name) { this.name=name; if (!OperatingSystem.IsWindows()) linux=new(name); }
 public override string ToString()=>name;
 public Task OpenAsync(PortConfiguration config) {
  if(linux!=null)return linux.OpenAsync(config);
  var c=(SerialPortConfiguration)config;
  if(c.DataReceived!=null)throw new NotSupportedException("Callback mode is unsupported.");
  Dispose(); windows=new SerialPort(name,c.BaudRate,Parity.None,8,StopBits.One) { Handshake=Handshake.None, ReadTimeout=Math.Max(1,c.Timeout),WriteTimeout=5000 };
  try { windows.Open(); } catch { Dispose(); throw; } return Task.CompletedTask;
 }
 public Task Send(byte[] b) { if(linux!=null)return linux.Send(b); windows!.Write(b,0,b.Length);return Task.CompletedTask; }
 public Task<int> Receive(byte[] b,int o,int c) {if(linux!=null)return linux.Receive(b,o,c);if(c==0)return Task.FromResult(0);try{return Task.FromResult(windows!.Read(b,o,c));}catch(TimeoutException){return Task.FromResult(0);} }
 public Task ChangeBaudRate(int b) {if(linux!=null)return linux.ChangeBaudRate(b);windows!.BaudRate=b;return Task.CompletedTask;}
 public Task DiscardBuffers() {if(linux!=null)return linux.DiscardBuffers();windows!.DiscardInBuffer();windows.DiscardOutBuffer();return Task.CompletedTask;}
 public Task<int> GetReceiveQueueSize()=>linux!=null?linux.GetReceiveQueueSize():Task.FromResult(windows!.BytesToRead);
 public void SetTimeout(int m){if(linux!=null)linux.SetTimeout(m);else if(windows!=null)windows.ReadTimeout=Math.Max(1,m);}
 public void Dispose(){linux?.Dispose();windows?.Dispose();windows=null;}
}
