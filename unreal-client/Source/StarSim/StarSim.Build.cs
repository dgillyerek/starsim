using System.IO;
using UnrealBuildTool;

public class StarSim : ModuleRules
{
	public StarSim(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"Engine",
			"InputCore",
			"Niagara",
			"EnhancedInput",
			"Slate",
			"SlateCore"
		});

		string DllPath = Path.Combine(ModuleDirectory, "../../Binaries/Win64/sim_abi.dll");
		if (File.Exists(DllPath))
		{
			RuntimeDependencies.Add(DllPath);
		}
	}
}
