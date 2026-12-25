// Compile as a test entry point in place of PicoHost.cs against the same VRCFT libraries.
using System;
using VRCFaceTracking;
using U=VRCFaceTracking.Core.Params.Expressions.UnifiedExpressions;
class TongueFilterTests {
    static void Check(bool valid,string message){
        if(!valid)throw new Exception(message);
    }
    static void Main(){
        var f=new TongueFilter();
        for(int t=0;t<=200;t+=10)Check(f.Step(t%20==0?.48f:.4f,.8f,t)==0,"center jitter");
        for(int t=210;t<=250;t+=10)Check(f.Step(-.7f,.8f,t)==(t==250?-1:0),"left dwell");
        for(int t=260;t<460;t+=10)Check(f.Step(t%20==0?-.22f:-.6f,.8f,t)==-1,"hysteresis");
        for(int t=460;t<=570;t+=10){
            Check(f.Step(0,0,t)==-1 && Math.Abs(f.Extension-.8f)<.001f,"short dropout");
        }
        Check(f.Step(-1,.9f,580)==-1 && f.Extension>.8f && f.Extension<.9f,"recovery");
        for(int t=590;t<=630;t+=10)Check(f.Step(.98f,.9f,t)==(t==630?1:-1),"reverse");
        for(int t=640;t<=700;t+=10)Check(f.Step(.03f,.9f,t)==(t==700?0:1),"center");
        for(int t=710;t<=760;t+=10)f.Step(1,.9f,t);
        for(int t=770;t<=880;t+=10)Check(f.Step(0,0,t)==1,"hold");
        Check(f.Step(0,0,890)==0 && f.Extension>0 && f.Extension<.9f,"release");
        for(int t=900;t<=1100;t+=10)Check(f.Step(1,0,t)==0,"retracted");
        Check(f.Extension==0,"fade");
        Check(f.Step(-1,.8f,1500)==0,"stale");
        f.Reset();
        Check(f.Step(0,0,1510)==0 && f.Extension==0,"reset");
        var bridge=new SpaceBridge();
        var d=UnifiedTracking.Data;
        var sh=d.Shapes;
        sh[(int)U.TongueUp].Weight=.4f;
        float previousX=0;
        for(int t=0;t<=400;t+=10){
            bridge.ClearTongueEstimate();
            sh[(int)U.TongueOut].Weight=t>=100 && t<=180?0f:.8f;
            bridge.ApplyTongueX(t<100?-1:t<=180?0:1,.63f,t);
            float x=sh[(int)U.TongueRight].Weight-sh[(int)U.TongueLeft].Weight;
            Check(x>=-1 && x<=1,"lateral range");
            Check(sh[(int)U.TongueRight].Weight==0 || sh[(int)U.TongueLeft].Weight==0,"single direction");
            if(t>=40 && t<=100)Check(x<=previousX,"left to center transition");
            if(t>=230)Check(x>=previousX,"center to right transition");
            previousX=x;
            Check(sh[(int)U.TongueOut].Weight==.8f,"native extension hold");
            Check(sh[(int)U.TongueUp].Weight==.4f,"up");
            var blob=new byte[VRCFaceTracking.Core.Params.Data.UnifiedTrackingData.SerializedLength];
            d.CopyTo(ref blob);
        }
        Check(previousX>.95f,"right endpoint");
        bridge.ClearTongueEstimate();
        sh[(int)U.TongueLeft].Weight=.6f;
        bridge.ApplyTongueX(1,1,410);
        Check(sh[(int)U.TongueLeft].Weight==.6f && sh[(int)U.TongueRight].Weight==0,"native axis");
        bridge.ClearTongueEstimate();
        sh[(int)U.TongueLeft].Weight=0;
        sh[(int)U.TongueOut].Weight=0;
        bridge.ApplyTongueX(1,0,420);
        Check(sh[(int)U.TongueOut].Weight==0 && sh[(int)U.TongueRight].Weight==0,"off");
        Console.WriteLine("Three-state tongue direction, hold, fade, native axes, reset and bypass OK");
    }
}
