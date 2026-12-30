using System;
using System.IO;
using System.Reflection;
using System.IO.MemoryMappedFiles;
using VRCFaceTracking;
using U=VRCFaceTracking.Core.Params.Expressions.UnifiedExpressions;
public sealed class SpaceBridge:ExtTrackingModule {
    ExtTrackingModule pico;
    MemoryMappedFile map;
    MemoryMappedViewAccessor view;
    float[] w=new float[70];
    readonly float[] raw=new float[74];
    const int RawOffset=512;
    long lastRaw;
    bool eyes,face;
    readonly float[] groups=new float[15];
    static int Group(U u) => u switch {
        U.JawOpen => 0,
        U.JawLeft or U.JawRight => 1,
        U.JawForward => 2,
        U.MouthUpperLeft or U.MouthLowerLeft or U.MouthUpperRight or U.MouthLowerRight => 3,
        U.MouthCornerPullLeft or U.MouthCornerPullRight or U.MouthCornerSlantLeft or U.MouthCornerSlantRight or U.MouthDimpleLeft or U.MouthDimpleRight => 4,
        U.MouthFrownLeft or U.MouthFrownRight => 5,
        U.MouthUpperUpLeft or U.MouthUpperUpRight or U.MouthUpperDeepenLeft or U.MouthUpperDeepenRight or U.MouthLowerDownLeft or U.MouthLowerDownRight or U.MouthStretchLeft or U.MouthStretchRight => 6,
        U.LipPuckerUpperLeft or U.LipPuckerUpperRight or U.LipPuckerLowerLeft or U.LipPuckerLowerRight or U.LipFunnelLowerLeft or U.LipFunnelUpperLeft or U.LipFunnelLowerRight or U.LipFunnelUpperRight => 7,
        U.CheekPuffLeft or U.CheekPuffRight => 8,
        U.MouthClosed or U.MouthRaiserUpper or U.MouthRaiserLower => 9,
        U.BrowInnerUpLeft or U.BrowInnerUpRight or U.BrowOuterUpLeft or U.BrowOuterUpRight => 10,
        U.BrowLowererLeft or U.BrowLowererRight or U.BrowPinchLeft or U.BrowPinchRight => 11,
        _ => 13
    };
    public override (bool SupportsEye,bool SupportsExpression) Supported => (true,true);
    internal void InitializeSteamLink(){
        map=MemoryMappedFile.OpenExisting("PicoSoloTemplateV1");
        view=map.CreateViewAccessor();
        eyes=face=true;
    }

    // Steam Link supplies the uncalibrated layer directly, in meta70.txt order.
    // Take a stable snapshot once, then reapply it before every calibration pass.
    internal bool ReadSteamLink(){
        long seq=view.ReadInt64(RawOffset);
        if(seq<=0)return false;
        long age=Environment.TickCount64-view.ReadInt64(RawOffset+8);
        if(age<0 || age>150){tongue.Reset();return false;}
        if(seq!=lastRaw){
            view.ReadArray(RawOffset+16,raw,0,raw.Length);
            if(view.ReadInt64(RawOffset)!=seq)return false;
            foreach(float value in raw)if(!float.IsFinite(value))return false;
            lastRaw=seq;
        }
        ClearTongueEstimate();
        var d=UnifiedTracking.Data;
        d.Eye.Left.Gaze.x=raw[70]; d.Eye.Left.Gaze.y=raw[71];
        d.Eye.Right.Gaze.x=raw[72]; d.Eye.Right.Gaze.y=raw[73];
        d.Eye.Left.Openness=1f-raw[12]; d.Eye.Right.Openness=1f-raw[13];
        d.Eye.Left.PupilDiameter_MM=d.Eye.Right.PupilDiameter_MM=5f;
        d.Eye._minDilation=0; d.Eye._maxDilation=10;
        d.Shapes[(int)U.EyeSquintLeft].Weight=raw[28];
        d.Shapes[(int)U.EyeSquintRight].Weight=raw[29];
        d.Shapes[(int)U.EyeWideLeft].Weight=raw[59];
        d.Shapes[(int)U.EyeWideRight].Weight=raw[60];
        d.Shapes[(int)U.CheekSuckLeft].Weight=raw[6];
        d.Shapes[(int)U.CheekSuckRight].Weight=raw[7];
        d.Shapes[(int)U.TongueOut].Weight=raw[68];
        ApplyWeights(raw,1f,false,0f,true);
        ApplyCalibration();
        return true;
    }
    public override (bool eyeSuccess,bool expressionSuccess) Initialize(bool eyeAvailable,bool expressionAvailable){
        var dir=Path.GetDirectoryName(typeof(SpaceBridge).Assembly.Location);
        var dll=Assembly.LoadFrom(Path.Combine(dir,"VRCFTPicoModule.dll"));
        pico=(ExtTrackingModule)Activator.CreateInstance(dll.GetType("VRCFTPicoModule.VRCFTPicoModule",true));
        pico.Logger=Logger; pico.ModuleInformation=ModuleInformation; pico.Status=Status;
        (eyes,face)=pico.Initialize(eyeAvailable,expressionAvailable);
        ModuleInformation=pico.ModuleInformation;
        ModuleInformation.Name="Pinch · PICO";
        try {
            map=MemoryMappedFile.CreateOrOpen("PicoSoloTemplateV1",512);
            view=map.CreateViewAccessor();
        }catch(IOException){}
        return (eyes,face);
    }
    // VRCFT derives EyeLid from openness and EyeWide. Leave gaze and squint native.
    internal static void ApplyEyelids(float mix,float gain,float left,float right){
        if(!float.IsFinite(gain) || gain<=0 || mix<=0)return;
        float strength=mix*Math.Min(1f,gain);
        var d=UnifiedTracking.Data;
        if(left>0){
            float keep=1f-strength*left;
            d.Eye.Left.Openness*=keep;
            d.Shapes[(int)U.EyeWideLeft].Weight*=keep;
        }
        if(right>0){
            float keep=1f-strength*right;
            d.Eye.Right.Openness*=keep;
            d.Shapes[(int)U.EyeWideRight].Weight*=keep;
        }
    }
    // PICO can leave unsupported axes unchanged between updates.
    // Filter at the native output rate. Calibration still reads one unfiltered frame.
    readonly TongueFilter tongue=new TongueFilter();
    int estimatedTongue=-1;
    float originalOut;
    bool replacedOut;
    internal void ClearTongueEstimate(){
        var shapes=UnifiedTracking.Data.Shapes;
        if(estimatedTongue>=0)shapes[estimatedTongue].Weight=0;
        if(replacedOut)shapes[(int)U.TongueOut].Weight=originalOut;
        estimatedTongue=-1;
        replacedOut=false;
    }
    internal void ApplyTongueX(float x,float mix,long now){
        var shapes=UnifiedTracking.Data.Shapes;
        float raw=shapes[(int)U.TongueOut].Weight;
        if(mix<=0 || !float.IsFinite(raw) || !float.IsFinite(x) || Math.Abs(x)>1){
            tongue.Reset();
            return;
        }
        tongue.Step(x,raw,now);
        originalOut=raw;
        replacedOut=true;
        shapes[(int)U.TongueOut].Weight=tongue.Extension;
        // Preserve real lateral tracking while blending the inferred axis.
        if(shapes[(int)U.TongueLeft].Weight>0 || shapes[(int)U.TongueRight].Weight>0)return;
        float lateral=tongue.Lateral;
        if(lateral<0){
            estimatedTongue=(int)U.TongueLeft;
            shapes[estimatedTongue].Weight=-lateral;
        }else if(lateral>0){
            estimatedTongue=(int)U.TongueRight;
            shapes[estimatedTongue].Weight=lateral;
        }
    }
    public override void Update(){
        ClearTongueEstimate();
        pico.Status=Status; pico.Update();
        ApplyCalibration();
    }
    void ApplyCalibration(){
        if(view==null)return;
        long seq=view.ReadInt64(0);
        long age=DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()-view.ReadInt64(8);
        if(seq<=0 || age<0 || age>180){tongue.Reset();return;}
        view.ReadArray(16,w,0,70);
        float mix=view.ReadSingle(320);
        float tongueX=view.ReadSingle(428);
        bool custom=view.ReadInt32(352)==0x464D3031;
        if(custom)view.ReadArray(356,groups,0,groups.Length);
        if(view.ReadInt64(0)!=seq || !float.IsFinite(mix))return;
        mix=Math.Clamp(mix,0,1);
        foreach(float v in w) if(!float.IsFinite(v)||v<0||v>1)return;
        ApplyWeights(w,mix,custom,tongueX,false);
        var d=UnifiedTracking.Data;
        view.Write(328,d.Shapes[(int)U.TongueDown].Weight);view.Write(332,mix);view.Write(312,face?d.Shapes[(int)U.JawOpen].Weight:-1f);
        view.Write(316,eyes?d.Eye.Left.Openness:-1f);
        view.Write(424,eyes?d.Eye.Right.Openness:-1f);
        view.Write(432,d.Shapes[(int)U.TongueRight].Weight-d.Shapes[(int)U.TongueLeft].Weight);
        view.Write(336,d.Shapes[(int)U.JawRight].Weight-d.Shapes[(int)U.JawLeft].Weight);
        view.Write(340,d.Shapes[(int)U.MouthUpperRight].Weight-d.Shapes[(int)U.MouthUpperLeft].Weight);
        view.Write(344,d.Shapes[(int)U.TongueUp].Weight-d.Shapes[(int)U.TongueDown].Weight);
        view.Write(348,d.Shapes[(int)U.TongueOut].Weight);
        view.Write(416,custom?0x464D3031:0);
        view.Write(420,custom?groups[0]:1f);
        view.Write(304,seq);
    }
    void ApplyWeights(float[] w,float mix,bool custom,float tongueX,bool native){
        var d=UnifiedTracking.Data;
        float Blend(float raw,float target,float amount) => Math.Clamp(raw+(target-raw)*amount,0,1);
        void Set(U u,float v){
            float raw=d.Shapes[(int)u].Weight;
            float local=custom?groups[Group(u)]:1f;
            if(!float.IsFinite(local)||local<=0)return;
            float amount=mix*Math.Min(1f,local);
            d.Shapes[(int)u].Weight=Blend(raw,v,amount);
        }
        if(eyes){
            if(custom)ApplyEyelids(mix,groups[14],w[12],w[13]);
            // Brow gains are independent of eyelid calibration.
            Set(U.BrowInnerUpLeft,w[22]);Set(U.BrowInnerUpRight,w[23]);
            Set(U.BrowOuterUpLeft,w[57]);Set(U.BrowOuterUpRight,w[58]);
            Set(U.BrowPinchLeft,w[0]);Set(U.BrowLowererLeft,w[0]);
            Set(U.BrowPinchRight,w[1]);Set(U.BrowLowererRight,w[1]);
        }
        if(face){
            if(!native)ApplyTongueX(tongueX,mix*(custom?groups[12]:1f),Environment.TickCount64);
            Set(U.JawOpen,w[24]);Set(U.JawLeft,w[25]);Set(U.JawRight,w[26]);Set(U.JawForward,w[27]);
            Set(U.MouthClosed,w[50]);
            Set(U.MouthUpperLeft,w[53]);Set(U.MouthLowerLeft,w[53]);
            Set(U.MouthUpperRight,w[54]);Set(U.MouthLowerRight,w[54]);
            Set(U.MouthRaiserUpper,w[9]);Set(U.MouthRaiserLower,w[8]);
            Set(U.LipFunnelLowerLeft,w[34]);Set(U.LipFunnelUpperLeft,w[35]);
            Set(U.LipFunnelLowerRight,w[36]);Set(U.LipFunnelUpperRight,w[37]);
            Set(U.LipSuckLowerLeft,w[44]);Set(U.LipSuckUpperLeft,w[45]);
            Set(U.LipSuckLowerRight,w[46]);Set(U.LipSuckUpperRight,w[47]);
            Set(U.MouthCornerPullLeft,w[32]);
            Set(U.MouthCornerSlantLeft,w[32]);
            Set(U.MouthFrownLeft,w[30]);
            Set(U.MouthLowerDownLeft,w[51]);
            Set(U.MouthDimpleLeft,w[10]);
            Set(U.MouthTightenerLeft,w[48]);
            Set(U.MouthPressLeft,w[38]);
            Set(U.MouthStretchLeft,w[42]);
            Set(U.LipPuckerUpperLeft,w[40]);
            Set(U.LipPuckerLowerLeft,w[40]);
            Set(U.CheekPuffLeft,w[2]);
            Set(U.CheekSquintLeft,w[4]);
            Set(U.NoseSneerLeft,w[55]);
            float leftLift=native?w[61]:Math.Max(0,w[61]-w[55]);
            Set(U.MouthUpperUpLeft,leftLift);
            Set(U.MouthUpperDeepenLeft,leftLift);
            Set(U.MouthCornerPullRight,w[33]);
            Set(U.MouthCornerSlantRight,w[33]);
            Set(U.MouthFrownRight,w[31]);
            Set(U.MouthLowerDownRight,w[52]);
            Set(U.MouthDimpleRight,w[11]);
            Set(U.MouthTightenerRight,w[49]);
            Set(U.MouthPressRight,w[39]);
            Set(U.MouthStretchRight,w[43]);
            Set(U.LipPuckerUpperRight,w[41]);
            Set(U.LipPuckerLowerRight,w[41]);
            Set(U.CheekPuffRight,w[3]);
            Set(U.CheekSquintRight,w[5]);
            Set(U.NoseSneerRight,w[56]);
            float rightLift=native?w[62]:Math.Max(0,w[62]-w[56]);
            Set(U.MouthUpperUpRight,rightLift);
            Set(U.MouthUpperDeepenRight,rightLift);
        }
    }
    public override void Teardown(){try{pico?.Teardown();}finally{view?.Dispose();map?.Dispose();}}
}

internal sealed class TongueFilter {
    // Separate thresholds prevent a held gesture from toggling at its boundary.
    const float Enter=.45f, Leave=.18f, Extend=.09f, Retract=.06f;
    const int ConfirmMs=40, CenterMs=60, HoldMs=120;
    // Reach the opposite side within the existing 180 ms post-confirmation window.
    const double LateralSmoothMs=45, ExtensionSmoothMs=32;
    long last=-1, lastSeen=-1, candidateSince;
    int side,candidate;
    float lateral;
    public float Extension {get; private set;}

    public void Reset(){
        last=lastSeen=-1;
        candidate=side=0;
        lateral=0;
        Extension=0;
    }

    public int Step(float x,float raw,long now){
        if(last>=0 && (now<last || now-last>150))Reset();
        long dt=last<0?0:now-last;
        last=now;
        raw=Math.Clamp(raw,0f,1f);
        bool tracked=raw>=(lastSeen<0?Extend:Retract);
        if(!tracked){
            candidate=side;
            if(lastSeen>=0 && now-lastSeen<=HoldMs){
                lateral+=(side-lateral)*(float)(1-Math.Exp(-dt/LateralSmoothMs));
                return side;
            }
            lastSeen=-1;
            candidate=side=0;
            Extension*=(float)Math.Exp(-dt/ExtensionSmoothMs);
            lateral+=(0-lateral)*(float)(1-Math.Exp(-dt/LateralSmoothMs));
            if(Math.Abs(lateral)<.01f)lateral=0;
            if(Extension<.01f)Extension=0;
            return 0;
        }
        if(lastSeen<0 && Extension==0)Extension=raw;
        else Extension+=(raw-Extension)*(float)(1-Math.Exp(-dt/ExtensionSmoothMs));
        lastSeen=now;
        int next=x>=Enter?1:x<=-Enter?-1:side*x>Leave?side:0;
        if(next!=candidate){
            candidate=next;
            candidateSince=now;
        }
        if(candidate!=side && now-candidateSince>=(candidate==0?CenterMs:ConfirmMs))
            side=candidate;
        lateral+=(side-lateral)*(float)(1-Math.Exp(-dt/LateralSmoothMs));
        return side;
    }
    public float Lateral => lateral;
}
