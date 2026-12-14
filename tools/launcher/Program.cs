using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly:AssemblyTitle("BA Local Launcher")]
[assembly:AssemblyFileVersion("1.0.166.0")]
[assembly:AssemblyVersion("1.0.166.0")]

internal static class Launcher {
    [STAThread]
    static int Main(string[] args) {
        bool check = args.Length==1 && args[0]=="--check";
        bool panel = args.Length==1 && args[0]=="--console";
        if (args.Length>0 && !check && !panel) return 2;
        try {
            string root=AppDomain.CurrentDomain.BaseDirectory;
            string script=Path.Combine(root, "desktop.ps1");
            foreach (string name in new [] { "desktop.ps1", "setup.ps1", @"tools\desktop-worker.ps1",
                    @"tools\game-window.ps1", @"tools\first-run.ps1", @"tools\desktop-state.ps1",
                    @"tools\install-registry.ps1" }) {
                if (!File.Exists(Path.Combine(root,name)))
                    throw new FileNotFoundException("请将启动器更新包完整解压至原私服工具目录。缺少 " + name);
            }
            var command = new ProcessStartInfo {
                FileName = Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
                Arguments = "-NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File \"" +
                    script + "\"" + (check ? " -SmokeTest" : panel ? "" : " -StartOnOpen"),
                WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
                WindowStyle = ProcessWindowStyle.Hidden
            };
            using (Process p=Process.Start(command)) {
                p.WaitForExit();
                if(p.ExitCode!=0 && !check)
                    MessageBox.Show("控制台启动失败，请检查安装目录与管理员授权。","BA Local");
                return p.ExitCode;
            }
        } catch(Exception e) {
            if (!check) MessageBox.Show(e.Message,"BA Local");
            return 1;
        }
    }
}
