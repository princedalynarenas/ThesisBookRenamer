using System;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using Microsoft.Win32;

namespace ThesisBookRenamer.Desktop
{
    public partial class MainWindow : Window
    {
        private static readonly string BaseDir = AppContext.BaseDirectory;
        private static readonly string RepoRoot = ResolveRepoRoot();

        private readonly string _rustExe =
            File.Exists(Path.Combine(BaseDir, "thesis_renamer_engine.exe"))
                ? Path.Combine(BaseDir, "thesis_renamer_engine.exe")
                : File.Exists(Path.Combine(RepoRoot, @"src\engine\target\release\thesis_renamer_engine.exe"))
                    ? Path.Combine(RepoRoot, @"src\engine\target\release\thesis_renamer_engine.exe")
                    : Path.Combine(RepoRoot, @"src\engine\target\debug\thesis_renamer_engine.exe");

        private readonly bool _useBundledWorker = File.Exists(Path.Combine(BaseDir, "thesis_ai_worker.exe"));

        private readonly string _workerExe =
            File.Exists(Path.Combine(BaseDir, "thesis_ai_worker.exe"))
                ? Path.Combine(BaseDir, "thesis_ai_worker.exe")
                : Path.Combine(RepoRoot, @"src\ai_worker\.venv\Scripts\python.exe");

        private readonly string _pythonMain = Path.Combine(RepoRoot, @"src\ai_worker\main.py");

        private static string ResolveRepoRoot()
        {
            var dir = new DirectoryInfo(AppContext.BaseDirectory);
            while (dir != null)
            {
                if (Directory.Exists(Path.Combine(dir.FullName, "src", "ai_worker")))
                    return dir.FullName;
                dir = dir.Parent;
            }
            return AppContext.BaseDirectory;
        }

        private CancellationTokenSource? _cts;
        private Process? _activeProcess;
        private string? _lastOutputRoot;

        public MainWindow()
        {
            InitializeComponent();
            AppendLog("Thesis Book Renamer ready.");
            AppendLog($"Rust Engine: {(File.Exists(_rustExe) ? "Found" : "Missing")}");

            var workerReady = _useBundledWorker
                ? File.Exists(_workerExe)
                : File.Exists(_workerExe) && File.Exists(_pythonMain);
            AppendLog($"Python AI Worker: {(workerReady ? "Found" : "Missing")}");
        }

        private void BtnBrowseZip_Click(object sender, RoutedEventArgs e)
        {
            var dlg = new OpenFileDialog
            {
                Title = "Select Thesis Book ZIP File",
                Filter = "ZIP Archives (*.zip)|*.zip|All Files (*.*)|*.*"
            };
            if (dlg.ShowDialog() == true)
            {
                TxtZipPath.Text = dlg.FileName;
            }
        }

        private void BtnBrowseOutput_Click(object sender, RoutedEventArgs e)
        {
            var dlg = new OpenFolderDialog
            {
                Title = "Select Output Folder"
            };
            if (dlg.ShowDialog() == true)
            {
                TxtOutputDir.Text = dlg.FolderName;
            }
        }

        private async void BtnStart_Click(object sender, RoutedEventArgs e)
        {
            var zipPath = TxtZipPath.Text.Trim();
            var outputDir = TxtOutputDir.Text.Trim();

            if (string.IsNullOrEmpty(zipPath) || !File.Exists(zipPath))
            {
                MessageBox.Show("Please select a valid input ZIP file.", "Missing ZIP", MessageBoxButton.OK, MessageBoxImage.Warning);
                return;
            }
            if (string.IsNullOrEmpty(outputDir) || !Directory.Exists(outputDir))
            {
                MessageBox.Show("Please select a valid output directory.", "Missing Output Folder", MessageBoxButton.OK, MessageBoxImage.Warning);
                return;
            }

            SetRunningState(true);
            _cts = new CancellationTokenSource();
            _lastOutputRoot = Path.Combine(outputDir, "Thesis_Book_Renamer_Output");
            var manifestPath = Path.Combine(_lastOutputRoot, ".state", "manifest.json");

            try
            {
                // Stage 1: Rust ZIP Extraction & SHA-256 Hashing
                TxtStage.Text = "Stage: Extracting ZIP & detecting duplicates (Rust)...";
                AppendLog($"--- Starting Rust engine on {Path.GetFileName(zipPath)} ---");

                var rustExit = await RunProcessAsync(
                    _rustExe,
                    $"\"{zipPath}\" \"{outputDir}\"",
                    line => { /* suppress full manifest JSON dump in log */ },
                    _cts.Token);

                if (rustExit != 0)
                {
                    AppendLog($"Rust engine exited with code {rustExit}.");
                    TxtStage.Text = "Stage: Error during extraction";
                    return;
                }

                if (!File.Exists(manifestPath))
                {
                    AppendLog("Error: manifest.json was not created.");
                    TxtStage.Text = "Stage: Error (missing manifest)";
                    return;
                }

                AppendLog($"Extraction complete. Manifest saved to {manifestPath}");

                // Stage 2: Python AI Recognition & Renaming
                TxtStage.Text = "Stage: Analyzing images with Gemini AI (Python)...";
                AppendLog("--- Starting Python AI worker ---");

                var sw = Stopwatch.StartNew();
                var minConf = double.TryParse(TxtMinConfidence.Text.Trim(), out var c)
                    ? c.ToString("0.00", System.Globalization.CultureInfo.InvariantCulture)
                    : "0.85";
                var delaySec = double.TryParse(TxtApiDelay.Text.Trim(), out var d)
                    ? d.ToString("0.0", System.Globalization.CultureInfo.InvariantCulture)
                    : "4.2";
                var retryFlag = ChkRetryErrors.IsChecked == true ? " --retry-errors" : "";

                var pyArgs = _useBundledWorker
                    ? $"\"{manifestPath}\" --min-confidence {minConf} --delay {delaySec}{retryFlag}"
                    : $"\"{_pythonMain}\" \"{manifestPath}\" --min-confidence {minConf} --delay {delaySec}{retryFlag}";

                AppendLog($"Python options: --min-confidence {minConf} --delay {delaySec}{retryFlag}");

                var pyExit = await RunProcessAsync(
                    _workerExe,
                    pyArgs,
                    line => HandleWorkerLine(line, sw),
                    _cts.Token);

                sw.Stop();

                if (pyExit == 0)
                {
                    TxtStage.Text = "Stage: Complete!";
                    BtnOpenOutput.IsEnabled = Directory.Exists(_lastOutputRoot);
                    AppendLog($"All done in {sw.Elapsed:hh\\:mm\\:ss}.");
                }
                else
                {
                    TxtStage.Text = "Stage: Stopped with errors";
                    AppendLog($"Python AI worker exited with code {pyExit}.");
                }
            }
            catch (OperationCanceledException)
            {
                TxtStage.Text = "Stage: Cancelled";
                AppendLog("Processing cancelled by user.");
            }
            catch (Exception ex)
            {
                TxtStage.Text = "Stage: Error";
                AppendLog($"Exception: {ex.Message}");
            }
            finally
            {
                SetRunningState(false);
                _cts?.Dispose();
                _cts = null;
            }
        }

        private void HandleWorkerLine(string line, Stopwatch sw)
        {
            if (string.IsNullOrWhiteSpace(line)) return;

            try
            {
                using var doc = JsonDocument.Parse(line);
                var root = doc.RootElement;
                if (root.TryGetProperty("event", out var evProp))
                {
                    var ev = evProp.GetString();
                    if (ev == "progress")
                    {
                        var completed = root.GetProperty("completed").GetInt32();
                        var total = root.GetProperty("total").GetInt32();
                        var orig = root.GetProperty("original_name").GetString();
                        var status = root.GetProperty("status").GetString();
                        var newName = root.GetProperty("new_filename").GetString();

                        Dispatcher.Invoke(() =>
                        {
                            var pct = total > 0 ? (completed * 100.0 / total) : 0;
                            ProgressBarMain.Value = pct;
                            TxtPercent.Text = $"{pct:0}%";
                            TxtCounts.Text = $"Total: {total}  |  Completed: {completed}  |  Remaining: {total - completed}";

                            var minutes = sw.Elapsed.TotalMinutes;
                            if (minutes > 0.01 && completed > 0)
                            {
                                var speed = completed / minutes;
                                var remaining = total - completed;
                                var etaMin = speed > 0 ? remaining / speed : 0;
                                TxtSpeed.Text = $"Speed: {speed:0.0} img/min";
                                TxtEta.Text = remaining == 0
                                    ? "ETA: 0s"
                                    : $"ETA: {TimeSpan.FromMinutes(etaMin):hh\\:mm\\:ss}";
                            }

                            var note = root.TryGetProperty("notes", out var nProp) ? nProp.GetString() : "";
                            var suffix = status == "ERROR" && !string.IsNullOrEmpty(note) ? $" ({note})" : "";
                            AppendLog($"[{completed}/{total}] {status}: {orig} -> {newName}{suffix}");
                        });
                        return;
                    }
                    if (ev == "complete")
                    {
                        Dispatcher.Invoke(() => AppendLog($"Report saved: {root.GetProperty("report_csv").GetString()}"));
                        return;
                    }
                }
            }
            catch
            {
                // Not JSON, fall through to raw log
            }

            Dispatcher.Invoke(() => AppendLog(line));
        }

        private Task<int> RunProcessAsync(string fileName, string arguments, Action<string> onOutput, CancellationToken token)
        {
            var tcs = new TaskCompletionSource<int>();
            var psi = new ProcessStartInfo
            {
                FileName = fileName,
                Arguments = arguments,
                WorkingDirectory = BaseDir,
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                CreateNoWindow = true
            };

            // Load .env into child process environment so bundled thesis_ai_worker.exe always sees API keys
            var envPath = _useBundledWorker
                ? Path.Combine(BaseDir, ".env")
                : Path.Combine(RepoRoot, @"src\ai_worker\.env");

            if (File.Exists(envPath))
            {
                foreach (var rawLine in File.ReadAllLines(envPath))
                {
                    var line = rawLine.Trim();
                    if (string.IsNullOrEmpty(line) || line.StartsWith('#')) continue;
                    var idx = line.IndexOf('=');
                    if (idx <= 0) continue;
                    var key = line.Substring(0, idx).Trim();
                    var value = line.Substring(idx + 1).Trim().Trim('"');
                    psi.Environment[key] = value;
                }
            }

            var process = new Process { StartInfo = psi, EnableRaisingEvents = true };
            _activeProcess = process;

            process.OutputDataReceived += (_, e) => { if (e.Data != null) onOutput(e.Data); };
            process.ErrorDataReceived += (_, e) => { if (e.Data != null) Dispatcher.Invoke(() => AppendLog("[ERR] " + e.Data)); };
            process.Exited += (_, _) =>
            {
                _activeProcess = null;
                tcs.TrySetResult(process.ExitCode);
                process.Dispose();
            };

            token.Register(() =>
            {
                try { if (!process.HasExited) process.Kill(true); } catch { }
                tcs.TrySetCanceled(token);
            });

            process.Start();
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
            return tcs.Task;
        }

        private void BtnCancel_Click(object sender, RoutedEventArgs e)
        {
            _cts?.Cancel();
        }

        private void BtnOpenOutput_Click(object sender, RoutedEventArgs e)
        {
            if (!string.IsNullOrEmpty(_lastOutputRoot) && Directory.Exists(_lastOutputRoot))
            {
                Process.Start(new ProcessStartInfo("explorer.exe", _lastOutputRoot) { UseShellExecute = true });
            }
        }

        private void SetRunningState(bool running)
        {
            BtnStart.IsEnabled = !running;
            BtnBrowseZip.IsEnabled = !running;
            BtnBrowseOutput.IsEnabled = !running;
            BtnCancel.IsEnabled = running;
        }

        private void AppendLog(string message)
        {
            TxtLog.AppendText($"[{DateTime.Now:HH:mm:ss}] {message}{Environment.NewLine}");
            TxtLog.ScrollToEnd();
        }

        private void BtnApiKeys_Click(object sender, RoutedEventArgs e)
        {
            var envPath = _useBundledWorker
                ? Path.Combine(BaseDir, ".env")
                : Path.Combine(RepoRoot, @"src\ai_worker\.env");
            var win = new ApiKeysWindow(envPath) { Owner = this };
            if (win.ShowDialog() == true)
            {
                AppendLog($"Saved API keys to {envPath}");
            }
        }
    }
}
