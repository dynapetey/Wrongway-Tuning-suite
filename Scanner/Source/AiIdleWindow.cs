using System.Diagnostics;
using System.Text.Json;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Threading;

namespace WrongWay;

sealed partial class ScannerWindow
{
    private uint? aiSessionOs;
    private DateTimeOffset aiLastFrameUtc;
    private AiIdleWindow? aiIdleWindow;
    private bool AiIsFresh => live && hardware != null && DateTimeOffset.UtcNow - aiLastFrameUtc < TimeSpan.FromSeconds(3);
    private void OpenAiIdle()
    {
        if (aiIdleWindow != null) { aiIdleWindow.Activate(); return; }
        aiIdleWindow = new AiIdleWindow(
            () => AiIdleBridge.Snapshot(log, AiIsFresh ? "scanner-live" : live ? "scanner-stale" : "scanner-recorded", AiIsFresh ? aiSessionOs : null),
            () => AiIsFresh, () => { if (hardware == null) profile.SelectedItem = "AI Idle P59"; });
        aiIdleWindow.Closed += (_, _) => aiIdleWindow = null;
        aiIdleWindow.Show(this);
    }
}

sealed class AiIdleWindow : Window
{
    private readonly Func<string> snapshot;
    private readonly Func<bool> fresh;
    private readonly DispatcherTimer timer = new() { Interval = TimeSpan.FromSeconds(30) };
    private readonly TextBlock status = new() { TextWrapping = TextWrapping.Wrap };
    private readonly TextBox output = new() { IsReadOnly = true, AcceptsReturn = true, TextWrapping = TextWrapping.Wrap, FontFamily = new FontFamily("Consolas") };
    private readonly CheckBox auto = new() { Content = "Review every 30 seconds while recording", IsChecked = false };
    private readonly Button review = new() { Content = "Review current telemetry" };
    private bool busy, closed;

    public AiIdleWindow(Func<string> snapshot, Func<bool> fresh, Action profile)
    {
        this.snapshot = snapshot;
        this.fresh = fresh;
        Title = "WrongWay Suite - AI Idle | P59 Rev8l";
        Width = 900; Height = 700; MinWidth = 600; MinHeight = 420;
        Background = DeskUi.Frame;
        var choose = new Button { Content = "Select AI Idle P59 profile" };
        choose.Click += (_, _) => { profile(); status.Text = "Profile requested (only changes when scanner is idle). Start Record in Scanner."; };
        review.Click += async (_, _) => await Review();
        timer.Tick += async (_, _) => { if (auto.IsChecked == true && fresh()) await Review(); };
        var top = new StackPanel { Spacing = 8, Margin = new Thickness(12) };
        top.Children.Add(new TextBlock { Text = "AI IDLE / REV8l", FontSize = 20, FontWeight = FontWeight.Bold });
        top.Children.Add(new TextBlock { Text = "Local qwen2.5:1.5b | Read-only evidence | 14-entry protection policy | No PCM writes", TextWrapping = TextWrapping.Wrap });
        var buttons = new WrapPanel { Orientation = Orientation.Horizontal };
        buttons.Children.Add(choose); buttons.Children.Add(review); buttons.Children.Add(auto);
        top.Children.Add(buttons); top.Children.Add(status);
        var grid = new Grid { RowDefinitions = new RowDefinitions("Auto,*") };
        grid.Children.Add(top);
        output.Margin = new Thickness(12,0,12,12);
        Grid.SetRow(output,1); grid.Children.Add(output); Content = grid;
        Opened += async (_, _) => { timer.Start(); await Review(baselineOnly:true); };
        Closed += (_, _) => { closed = true; timer.Stop(); };
    }

    private async Task Review(bool baselineOnly = false)
    {
        if (busy || closed) return;
        busy = true; review.IsEnabled = false;
        status.Text = "Checking pinned baseline and telemetry. Local model may take up to 100 seconds.";
        try
        {
            string input = baselineOnly ? "{\"mode\":\"baseline\",\"channels\":[]}" : snapshot();
            string response = await AiIdleBridge.Run(input);
            if (!closed) { output.Text = response; status.Text = "Evidence review finished. Model text is advisory only; no PCM control."; }
        }
        catch (Exception ex) { if (!closed) status.Text = "Review blocked: " + ex.Message; }
        finally { busy = false; if (!closed) review.IsEnabled = true; }
    }
}

static class AiIdleBridge
{
    public static string Snapshot(ScanLog? log, string mode, uint? os)
    {
        if (log == null || log.Frames == 0) return JsonSerializer.Serialize(new { mode = "baseline", channels = Array.Empty<object>() });
        // Preserve original scanner names, units and raw values, not graphical display overrides.
        var channels = log.Channels.Where(c => !c.IsMath && c.Readings.Count > 0).Take(128).Select(c =>
        {
            int end = c.UpperBound(log.End);
            int start = Math.Max(c.UpperBound(log.End - 60001), end - 2000);
            return new { name = c.Name, unit = c.Unit, pid = c.Pid,
                samples = c.Readings.Skip(start).Take(end-start).Select(r => new { t = r.Time, number = r.Number is double v && double.IsFinite(v) ? r.Number : null, text = r.Text }).ToArray() };
        }).ToArray();
        return JsonSerializer.Serialize(new { mode, os, source = log.Name, end = log.End, channels });
    }

    public static async Task<string> Run(string input, string? argument = null)
    {
        string script = Path.Combine(AppContext.BaseDirectory, "Assets", "AiIdleBridge.py");
        if (!File.Exists(script)) throw new FileNotFoundException("AI Idle bridge missing", script);
        var start = new ProcessStartInfo(OperatingSystem.IsWindows() ? "py" : "python3")
        {
            UseShellExecute = false, RedirectStandardInput = true, RedirectStandardOutput = true,
            RedirectStandardError = true, CreateNoWindow = true
        };
        if (OperatingSystem.IsWindows()) start.ArgumentList.Add("-3");
        start.ArgumentList.Add("-X"); start.ArgumentList.Add("utf8"); start.ArgumentList.Add(script);
        if (argument != null) start.ArgumentList.Add(argument);
        using var process = Process.Start(start) ?? throw new IOException("Local Python could not start.");
        var stdout = process.StandardOutput.ReadToEndAsync();
        var stderr = process.StandardError.ReadToEndAsync();
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(110));
        try
        {
            await process.StandardInput.WriteAsync(input.AsMemory(), timeout.Token);
            process.StandardInput.Close();
            await process.WaitForExitAsync(timeout.Token);
        }
        catch (OperationCanceledException) { if (!process.HasExited) process.Kill(true); throw new TimeoutException("Local AI review timed out."); }
        string result = await stdout, error = await stderr;
        if (process.ExitCode != 0) throw new IOException("Evidence bridge failed: " + error);
        return result;
    }

    public static void SelfTest()
    {
        var log = new ScanLog("synthetic fixture");
        log.NoteFrame(1000);
        var c = new Channel(0, 12, "Engine Speed", "RPM");
        c.Readings.Add(new Reading(1000, 800));
        log.Channels.Add(c);
        using var data = JsonDocument.Parse(Snapshot(log, "scanner-live", 12587811));
        if (data.RootElement.GetProperty("os").GetInt32() != 12587811 ||
            data.RootElement.GetProperty("channels")[0].GetProperty("samples")[0].GetProperty("number").GetInt32() != 800)
            throw new InvalidDataException("AI Idle snapshot failed.");
        var settings = LiveScanner.ProfileSettings("AI Idle P59", 12587811);
        if (settings.Length < 13) throw new InvalidDataException("AI Idle profile missing channels.");
        Console.WriteLine(Run("", "--self-test").GetAwaiter().GetResult());
    }
}

