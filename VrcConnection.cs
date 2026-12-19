using System;
using System.ComponentModel;
using System.Net;
using System.Net.Http;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Extensions.Logging.Abstractions;
using VRCFaceTracking.Core.Contracts;
using VRCFaceTracking.Core.mDNS;
using VRCFaceTracking.Core.OSC.Query;
using VRCFaceTracking.Core.OSC.Query.mDNS;

// Run in a separate process so a network adapter change cannot take down tracking.
internal sealed class VrcConnection {
    sealed class Target : IOscTarget {
        public string DestinationAddress { get; set; } = "127.0.0.1";
        public int InPort { get; set; } = 9001;
        public int OutPort { get; set; } = 9000;
        public bool IsConnected { get; set; }
        public event PropertyChangedEventHandler PropertyChanged { add {} remove {} }
    }

    readonly SemaphoreSlim wake = new(0, 1);
    readonly object gate = new();
    int generation;
    IPEndPoint endpoint;
    bool loaded;
    readonly Target target = new();
    readonly HttpClient client = new(new HttpClientHandler {
        UseProxy = false, AllowAutoRedirect = false
    }) { Timeout = TimeSpan.FromSeconds(2), MaxResponseContentBufferSize = 8388608 };

    // Use the same reader as OscQueryConfigParser, including its split-read
    // recovery for truncated Unicode avatar names. It is internal to Core.
    static readonly Func<HttpClient,Uri,Task<OscQueryNode>> readAvatar =
        typeof(OscQueryNode).Assembly.GetType("VRCFaceTracking.Core.OSC.Query.OscQueryAvatarReader",true)
        .GetMethod("ReadAsync", System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Public).CreateDelegate<Func<HttpClient,Uri,Task<OscQueryNode>>>();

    void Refresh(bool changing) {
        lock (gate) {
            if (changing) {
                loaded = false;
                Console.WriteLine("loading");
            }
            generation++;
            if (wake.CurrentCount == 0) wake.Release();
        }
    }

    async Task Listen(UdpClient udp) {
        var address = Encoding.ASCII.GetBytes("/avatar/change\0");
        while (true) {
            var msg = await udp.ReceiveAsync();
            if (msg.Buffer.AsSpan().StartsWith(address))
                Refresh(true);
        }
    }

    async Task<int> OutputPort(Uri baseUri) {
        // Like VRCFT, default to 9000. A nonstandard port is optional.
        try {
            using var doc = JsonDocument.Parse(await client.GetStringAsync(new Uri(baseUri, "?HOST_INFO")));
            if (doc.RootElement.TryGetProperty("OSC_PORT", out var value) &&
                value.TryGetInt32(out int port) && port is > 0 and <= 65535) return port;
        } catch (Exception error) when (error is HttpRequestException or TaskCanceledException or JsonException or InvalidOperationException) {}
        return target.OutPort;
    }

    public async Task RunAsync(string inputIp,int inputPort) {
        Console.OutputEncoding = new UTF8Encoding(false);
        var dns = new MulticastDnsService(NullLogger<MulticastDnsService>.Instance);
        dns.OnVrcClientDiscovered += () => {
            var next = dns.VrchatClientEndpoint;
            if (next == null || !IPAddress.IsLoopback(next.Address)) return;
            lock (gate) {
                if (Equals(endpoint, next)) return;
                endpoint = next;
                Refresh(true);
            }
        };
        using var udp = new UdpClient(new IPEndPoint(IPAddress.Parse(inputIp),inputPort));
        Console.WriteLine("searching");
        dns.SendQuery("_oscjson._tcp.local");
        // Recreate Core's adapter list after an extended disconnect (VPN,
        // Wi-Fi changes). The supervising process restarts this helper.
        int attempts = 0;
        while (!await wake.WaitAsync(3000)) {
            if (++attempts >= 20) return;
            dns.SendQuery("_oscjson._tcp.local");
        }

        int oscPort = ((IPEndPoint)udp.Client.LocalEndPoint).Port;
        var listener = Listen(udp);
        var http = new HttpHandler(target,NullLogger<HttpHandler>.Instance);
        string name = "Pinch-" + Guid.NewGuid().ToString("N").Substring(0,6);
        http.SetAppName(name);
        http.OnHostInfoQueried += () => { lock (gate) { if (!loaded) Refresh(false); } };
        int httpPort;
        using (var probe = new TcpListener(IPAddress.Loopback,0)) {
            probe.Start();
            httpPort = ((IPEndPoint)probe.LocalEndpoint).Port;
        }
        http.BindTo($"http://127.0.0.1:{httpPort}/",oscPort);
        dns.Advertise("_oscjson._tcp",new AdvertisedService(name,httpPort,IPAddress.Loopback));
        var bound = IPAddress.Parse(inputIp);
        dns.Advertise("_osc._udp",new AdvertisedService(name,oscPort,bound.Equals(IPAddress.Any) ? IPAddress.Loopback : bound));
        Console.Error.WriteLine($"OSCQuery listening on {httpPort}, OSC on {oscPort}");
        int failures = 0;
        int outputPort = 0;
        IPEndPoint last = null;
        while (true) {
            if (listener.IsCompleted) await listener;
            int version;
            IPEndPoint current;
            lock (gate) { version = generation; current = endpoint; }
            try {
                var uri = new Uri($"http://{current}/");
                var avatar = await readAvatar(client, new Uri(uri,"avatar"));
                if (avatar.Contents == null || !avatar.Contents.ContainsKey("parameters")) {
                    throw new InvalidOperationException("Avatar parameters pending");
                }
                if (!Equals(last,current) || failures != 0) outputPort = await OutputPort(uri);
                last = current;
                var line = outputPort + " " + avatar.ToString();
                lock (gate) {
                    if (version == generation) {
                        Console.WriteLine(line);
                        loaded = true;
                        failures = 0;
                    }
                }
            } catch (Exception ex) {
                Console.Error.WriteLine("Avatar query failed: " + ex.GetBaseException().GetType().Name);
                lock (gate) {
                    if (version == generation && (++failures >= 2 || !loaded)) {
                        loaded = false;
                        Console.WriteLine(ex is HttpRequestException ? "offline" : "pending");
                    }
                }
                if (failures >= 20) return;
                dns.SendQuery("_oscjson._tcp.local");
            }
            // The callback is primary. Recheck periodically in case a UDP event was lost.
            await wake.WaitAsync(failures > 0 ? 1500 : 10000);
        }
    }
}
