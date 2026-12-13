// Anim Replacer helper: runs WolvenKit's importer with the game archives loaded,
// so .anims files can be rebuilt from .anims.glb (the stock CLI import never loads
// the archives, so it cannot find the rig).
// Usage: OarWkHost <gameDir> <rawDir> <outDir> [Anims|Mesh|Morphtarget]
// Must sit next to the WolvenKit.CLI dlls.
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

class Program
{
    static int Main(string[] a)
    {
        var d0 = AppContext.BaseDirectory;
        AppDomain.CurrentDomain.AssemblyResolve += (_, e) =>
        {
            var p = Path.Combine(d0, new AssemblyName(e.Name).Name + ".dll");
            return File.Exists(p) ? Assembly.LoadFrom(p) : null;
        };
        return Run(a);
    }

    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    static int Run(string[] a)
    {
        if (a.Length < 3) { Console.Error.WriteLine("usage: OarWkHost <gameDir> <rawDir> <outDir> [Anims|Mesh|Morphtarget]"); return 2; }
        var fmt = a.Length > 3 ? a[3] : "Anims";
        Environment.SetEnvironmentVariable("GltfImportArgs__ImportFormat", fmt);
        var dir = AppContext.BaseDirectory;
        var core = Assembly.LoadFrom(Path.Combine(dir, "WolvenKit.Core.dll"));
        var oodle = core.GetTypes().First(t => t.Name == "Oodle");
        foreach (var m in oodle.GetMethods(BindingFlags.Static | BindingFlags.Public).Where(m => m.Name == "Load"))
        {
            var ps = m.GetParameters();
            var dll = Path.Combine(dir, "oo2ext_7_win64.dll");
            object[] margs = ps.Length == 0 ? null : ps.Select((p, i) => i == 0 && p.ParameterType == typeof(string) ? (object)dll : (p.HasDefaultValue ? p.DefaultValue : null)).ToArray();
            try { Console.WriteLine($"oodle Load({ps.Length}): {m.Invoke(null, margs)}"); break; }
            catch (Exception ex) { Console.WriteLine($"oodle Load({ps.Length}) failed: {ex.InnerException?.Message ?? ex.Message}"); }
        }
        var cli = Assembly.LoadFrom(Path.Combine(dir, "WolvenKit.CLI.dll"));
        var gh = cli.GetType("WolvenKit.CLI.GenericHost");
        var builder = (IHostBuilder)gh.GetMethod("CreateHostBuilder", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic).Invoke(null, new object[] { Array.Empty<string>() });
        var host = builder.Build();
        var sp = host.Services.CreateScope().ServiceProvider;
        var common = Assembly.LoadFrom(Path.Combine(dir, "WolvenKit.Common.dll"));
        var iam = common.GetTypes().First(t => t.Name == "IArchiveManager" && t.IsInterface);
        var am = sp.GetRequiredService(iam);
        var exe = new FileInfo(Path.Combine(a[0], "bin", "x64", "Cyberpunk2077.exe"));
        var load = am.GetType().GetMethods().First(m => m.Name == "LoadGameArchives" && m.GetParameters().Length >= 1 && m.GetParameters()[0].ParameterType == typeof(FileInfo));
        var args = load.GetParameters().Select((p, i) => i == 0 ? (object)exe : (p.HasDefaultValue ? p.DefaultValue : null)).ToArray();
        load.Invoke(am, args);
        Console.WriteLine("game archives loaded");
        var modkit = Assembly.LoadFrom(Path.Combine(dir, "WolvenKit.Modkit.dll"));
        var cf = modkit.GetTypes().First(t => t.Name == "ConsoleFunctions");
        var funcs = sp.GetRequiredService(cf);
        var imp = cf.GetMethod("ImportTask", new[] { typeof(FileSystemInfo[]), typeof(DirectoryInfo), typeof(bool) });
        var task = (Task<int>)imp.Invoke(funcs, new object[] { new FileSystemInfo[] { new DirectoryInfo(a[1]) }, new DirectoryInfo(a[2]), true });
        var r = task.GetAwaiter().GetResult();
        Console.WriteLine($"import result: {r}");
        return r;
    }
}
