using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;

namespace ThesisBookRenamer.Desktop
{
    public partial class ApiKeysWindow : Window
    {
        private readonly string _envPath;

        public ApiKeysWindow(string envPath)
        {
            InitializeComponent();
            _envPath = envPath;
            LoadKeys();
        }

        private void LoadKeys()
        {
            if (!File.Exists(_envPath)) return;
            foreach (var raw in File.ReadAllLines(_envPath))
            {
                var line = raw.Trim();
                if (line.StartsWith("#") || !line.Contains('=')) continue;
                var idx = line.IndexOf('=');
                var key = line.Substring(0, idx).Trim();
                var val = line.Substring(idx + 1).Trim();
                if (key == "GEMINI_API_KEY") TxtGeminiKey.Text = val;
                else if (key == "OPENROUTER_API_KEY") TxtOpenRouterKey.Text = val;
                else if (key == "GROQ_API_KEY") TxtGroqKey.Text = val;
            }
        }

        private void BtnSave_Click(object sender, RoutedEventArgs e)
        {
            var updates = new Dictionary<string, string>
            {
                ["GEMINI_API_KEY"] = TxtGeminiKey.Text.Trim(),
                ["OPENROUTER_API_KEY"] = TxtOpenRouterKey.Text.Trim(),
                ["OPENROUTER_FREE_MODEL"] = "openrouter/free",
                ["GROQ_API_KEY"] = TxtGroqKey.Text.Trim(),
                ["GROQ_VISION_MODEL"] = "meta-llama/llama-4-scout-17b-16e-instruct"
            };

            var lines = File.Exists(_envPath) ? File.ReadAllLines(_envPath).ToList() : new List<string>();
            var handled = new HashSet<string>();

            for (int i = 0; i < lines.Count; i++)
            {
                var trimmed = lines[i].Trim();
                if (trimmed.StartsWith("#") || !trimmed.Contains('=')) continue;
                var key = trimmed.Substring(0, trimmed.IndexOf('=')).Trim();
                if (updates.TryGetValue(key, out var newVal))
                {
                    lines[i] = $"{key}={newVal}";
                    handled.Add(key);
                }
            }

            foreach (var kv in updates)
            {
                if (!handled.Contains(kv.Key))
                    lines.Add($"{kv.Key}={kv.Value}");
            }

            Directory.CreateDirectory(Path.GetDirectoryName(_envPath)!);
            File.WriteAllLines(_envPath, lines);
            DialogResult = true;
            Close();
        }

        private void BtnCancel_Click(object sender, RoutedEventArgs e)
        {
            DialogResult = false;
            Close();
        }
    }
}
