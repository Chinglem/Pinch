using System;
using System.Collections.Generic;
using System.Reflection;
using VRCFaceTracking.Core.Params.Data;
using VRCFaceTracking.Core.Params;
using VRCFaceTracking.Core.OSC.DataTypes;
using System.IO;
using System.Diagnostics;
using System.Threading;
using VRCFaceTracking;
using VRCFaceTracking.Core.Library;
using Microsoft.Extensions.Logging.Abstractions;
class PicoHost {
    static void Main(string[] args) {
        using var parent=Process.GetProcessById(int.Parse(args[0]));
        parent.EnableRaisingEvents=true;
        parent.Exited+=(_,_)=>Environment.Exit(0);
        if (args.Length > 1 && args[1] == "--oscquery") {
            new VrcConnection().RunAsync(args.Length>2 ? args[2] : "127.0.0.1",args.Length>3 ? int.Parse(args[3]) : 0).GetAwaiter().GetResult();
            return;
        }
        var mod=new SpaceBridge {Logger=NullLogger.Instance, Status=ModuleState.Active};
        using var writer=new BinaryWriter(Console.OpenStandardOutput());
        Console.SetOut(Console.Error);
        try {
            bool steamLink=args.Length>1 && args[1]=="--steamlink";
            if(steamLink){
                mod.InitializeSteamLink();
            }else{
                var ok=mod.Initialize(true,true);
                Console.Error.WriteLine($"Eye={ok.Item1} Face={ok.Item2}");
                if(!ok.Item2) throw new Exception("PICO Connect unavailable");
            }
            // Use the same combined eye, lip and brow functions as the bundled VRCFT Core.
            var channels=new Dictionary<string,Func<UnifiedTrackingData,float>>();
            var boolChannels=new Dictionary<string,Func<UnifiedTrackingData,bool>>();
            var floatField=typeof(BaseParam<float>).GetField("_getValueFunc",BindingFlags.Instance|BindingFlags.NonPublic);
            var boolField=typeof(BaseParam<bool>).GetField("_getValueFunc",BindingFlags.Instance|BindingFlags.NonPublic);
            void AddChannels(string version,Parameter[] parameters){
                foreach(var group in parameters)
                    foreach(var (name,param) in group.GetParamNames()){
                        if(version=="v2" && !name.StartsWith("v2/"))continue;
                        if(param is BaseParam<float> f){
                            var key=version+"f|"+name;
                            channels.TryAdd(key,(Func<UnifiedTrackingData,float>)floatField.GetValue(f));
                        }else if(param is BaseParam<bool> b){
                            var key=version+"b|"+name;
                            boolChannels.TryAdd(key,(Func<UnifiedTrackingData,bool>)boolField.GetValue(b));
                        }
                    }
            }
            AddChannels("v1",UnifiedTracking.AllParameters_v1);
            AddChannels("v2",UnifiedTracking.AllParameters_v2);
            var allChannels=new Dictionary<string,Func<UnifiedTrackingData,float>>();
            foreach(var pair in channels)allChannels[pair.Key]=pair.Value;
            foreach(var pair in boolChannels)allChannels[pair.Key]=data=>boolChannels[pair.Key](data)?1f:0f;
            var faceBlob=new byte[UnifiedTrackingData.SerializedLength];
            for(int i=0;i<faceBlob.Length;i++){
                var index=i;
                allChannels[$"blob/{index:D3}"]=_=>faceBlob[index]/255f;
            }
            writer.Write(System.Text.Encoding.ASCII.GetBytes(string.Join(",",allChannels.Keys)+"\n"));
            var buf=new float[allChannels.Count];
            var bytes=new byte[8+buf.Length*4];
            var clock=Stopwatch.StartNew();
            long next=0;
            while(true) {
                if(steamLink){
                    if(!mod.ReadSteamLink()){
                        Thread.Sleep(4);
                        continue;
                    }
                }else{
                    mod.Update();
                }
                var d=UnifiedTracking.Data;
                if(!steamLink){
                    d.Shapes[(int)VRCFaceTracking.Core.Params.Expressions.UnifiedExpressions.CheekSuckLeft].Weight=0;
                    d.Shapes[(int)VRCFaceTracking.Core.Params.Expressions.UnifiedExpressions.CheekSuckRight].Weight=0;
                }
                d.CopyTo(ref faceBlob);
                int i=0;
                foreach(var get in allChannels.Values) buf[i++]=get(d);
                BitConverter.TryWriteBytes(bytes.AsSpan(0,8),Environment.TickCount64);
                Buffer.BlockCopy(buf,0,bytes,8,bytes.Length-8);
                writer.Write(bytes);
                next=Math.Max(next+10,clock.ElapsedMilliseconds);
                int delay=(int)(next-clock.ElapsedMilliseconds);
                if(delay>0) Thread.Sleep(delay);
            }
        } finally {mod.Teardown();}
    }
}
