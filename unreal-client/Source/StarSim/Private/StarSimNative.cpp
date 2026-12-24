#include "StarSimNative.h"
#include "HAL/PlatformProcess.h"
#include "Misc/Paths.h"

namespace StarSimFn
{
	using FnInitMatchup = void (*)(uint32, uint32, uint32);
	using FnStep = void (*)();
	using FnTerrainHeight = float (*)(float, float);
	using FnSetTuning = void (*)(uint32, float);
	using FnGetScratch = uint32* (*)();
	using FnCmdPos = void (*)(uint32, uint32, float, float);
	using FnCmdPosQ = void (*)(uint32, uint32, float, float, uint32);
	using FnCmdTarget = void (*)(uint32, uint32, uint32);
	using FnCmdSimple = void (*)(uint32, uint32);
	using FnCmdTrain = uint32 (*)(uint32, uint32);
	using FnCmdTrainAt = uint32 (*)(uint32, uint32, uint32);
	using FnCmdCancelTrain = uint32 (*)(uint32, uint32, uint32);
	using FnCmdBuild = uint32 (*)(uint32, uint32, float, float);
	using FnCmdBuildWorkers = uint32 (*)(uint32, uint32, float, float, uint32);
	using FnCmdCancelBuild = uint32 (*)(uint32, uint32);
	using FnCmdResumeBuild = uint32 (*)(uint32, uint32, uint32);
	using FnCmdSetRally = uint32 (*)(uint32, uint32, float, float, uint32);
	using FnCmdUpgrade = uint32 (*)(uint32, uint32);
	using FnGetFloatPtr = const float* (*)();
	using FnGetIntPtr = const int32* (*)();
	using FnGetStatsPtr = const uint32* (*)();
	using FnGetCount = uint32 (*)();

	static FnInitMatchup InitMatchup = nullptr;
	static FnStep Step = nullptr;
	static FnTerrainHeight TerrainHeight = nullptr;
	static FnSetTuning SetTuning = nullptr;
	static FnGetScratch GetScratch = nullptr;
	static FnCmdPos CmdMove = nullptr;
	static FnCmdPosQ CmdMoveQ = nullptr;
	static FnCmdPos CmdAttackMove = nullptr;
	static FnCmdTarget CmdAttackTarget = nullptr;
	static FnCmdSimple CmdStop = nullptr;
	static FnCmdSimple CmdHold = nullptr;
	static FnCmdPos CmdPatrol = nullptr;
	static FnCmdPos CmdAbility = nullptr;
	static FnCmdTrain CmdTrain = nullptr;
	static FnCmdTrainAt CmdTrainAt = nullptr;
	static FnCmdCancelTrain CmdCancelTrain = nullptr;
	static FnCmdBuild CmdBuild = nullptr;
	static FnCmdBuildWorkers CmdBuildWorkers = nullptr;
	static FnCmdCancelBuild CmdCancelBuild = nullptr;
	static FnCmdResumeBuild CmdResumeBuild = nullptr;
	static FnCmdSetRally CmdSetRally = nullptr;
	static FnCmdUpgrade CmdUpgrade = nullptr;
	static FnGetFloatPtr GetUnitsPtr = nullptr;
	static FnGetCount GetUnitsCount = nullptr;
	static FnGetFloatPtr GetProjPtr = nullptr;
	static FnGetCount GetProjCount = nullptr;
	static FnGetFloatPtr GetEventsPtr = nullptr;
	static FnGetCount GetEventsCount = nullptr;
	static FnGetFloatPtr GetZonesPtr = nullptr;
	static FnGetCount GetZonesCount = nullptr;
	static FnGetFloatPtr GetLinksPtr = nullptr;
	static FnGetCount GetLinksCount = nullptr;
	static FnGetFloatPtr GetBuildingsPtr = nullptr;
	static FnGetCount GetBuildingsCount = nullptr;
	static FnGetIntPtr GetEconomyPtr = nullptr;
	static FnGetCount GetEconomyLen = nullptr;
	static FnGetFloatPtr GetOrderQueuePtr = nullptr;
	static FnGetCount GetOrderQueueCount = nullptr;
	static FnGetStatsPtr GetStatsPtr = nullptr;
}

void* FStarSimNative::DllHandle = nullptr;

bool FStarSimNative::Load()
{
	if (DllHandle != nullptr)
	{
		return true;
	}

	const FString DllPath = FPaths::Combine(FPaths::ProjectDir(), TEXT("Binaries/Win64/sim_abi.dll"));
	DllHandle = FPlatformProcess::GetDllHandle(*DllPath);
	if (DllHandle == nullptr)
	{
		UE_LOG(LogTemp, Error, TEXT("StarSim: Failed to load sim_abi.dll at %s"), *DllPath);
		return false;
	}

	auto Bind = [](const TCHAR* Name) -> void*
	{
		return FPlatformProcess::GetDllExport(DllHandle, Name);
	};

	StarSimFn::InitMatchup = reinterpret_cast<StarSimFn::FnInitMatchup>(Bind(TEXT("sim_init_matchup")));
	StarSimFn::Step = reinterpret_cast<StarSimFn::FnStep>(Bind(TEXT("sim_step")));
	StarSimFn::TerrainHeight = reinterpret_cast<StarSimFn::FnTerrainHeight>(Bind(TEXT("sim_get_terrain_height")));
	StarSimFn::SetTuning = reinterpret_cast<StarSimFn::FnSetTuning>(Bind(TEXT("sim_set_tuning")));
	StarSimFn::GetScratch = reinterpret_cast<StarSimFn::FnGetScratch>(Bind(TEXT("sim_get_input_scratch_ptr")));
	StarSimFn::CmdMove = reinterpret_cast<StarSimFn::FnCmdPos>(Bind(TEXT("sim_cmd_move")));
	StarSimFn::CmdMoveQ = reinterpret_cast<StarSimFn::FnCmdPosQ>(Bind(TEXT("sim_cmd_move_q")));
	StarSimFn::CmdAttackMove = reinterpret_cast<StarSimFn::FnCmdPos>(Bind(TEXT("sim_cmd_attack_move")));
	StarSimFn::CmdAttackTarget = reinterpret_cast<StarSimFn::FnCmdTarget>(Bind(TEXT("sim_cmd_attack_target")));
	StarSimFn::CmdStop = reinterpret_cast<StarSimFn::FnCmdSimple>(Bind(TEXT("sim_cmd_stop")));
	StarSimFn::CmdHold = reinterpret_cast<StarSimFn::FnCmdSimple>(Bind(TEXT("sim_cmd_hold")));
	StarSimFn::CmdPatrol = reinterpret_cast<StarSimFn::FnCmdPos>(Bind(TEXT("sim_cmd_patrol")));
	StarSimFn::CmdAbility = reinterpret_cast<StarSimFn::FnCmdPos>(Bind(TEXT("sim_cmd_ability")));
	StarSimFn::CmdTrain = reinterpret_cast<StarSimFn::FnCmdTrain>(Bind(TEXT("sim_cmd_train")));
	StarSimFn::CmdTrainAt = reinterpret_cast<StarSimFn::FnCmdTrainAt>(Bind(TEXT("sim_cmd_train_at")));
	StarSimFn::CmdCancelTrain = reinterpret_cast<StarSimFn::FnCmdCancelTrain>(Bind(TEXT("sim_cmd_cancel_train")));
	StarSimFn::CmdBuild = reinterpret_cast<StarSimFn::FnCmdBuild>(Bind(TEXT("sim_cmd_build")));
	StarSimFn::CmdBuildWorkers = reinterpret_cast<StarSimFn::FnCmdBuildWorkers>(Bind(TEXT("sim_cmd_build_workers")));
	StarSimFn::CmdCancelBuild = reinterpret_cast<StarSimFn::FnCmdCancelBuild>(Bind(TEXT("sim_cmd_cancel_build")));
	StarSimFn::CmdResumeBuild = reinterpret_cast<StarSimFn::FnCmdResumeBuild>(Bind(TEXT("sim_cmd_resume_build")));
	StarSimFn::CmdSetRally = reinterpret_cast<StarSimFn::FnCmdSetRally>(Bind(TEXT("sim_cmd_set_rally")));
	StarSimFn::CmdUpgrade = reinterpret_cast<StarSimFn::FnCmdUpgrade>(Bind(TEXT("sim_cmd_upgrade")));
	StarSimFn::GetUnitsPtr = reinterpret_cast<StarSimFn::FnGetFloatPtr>(Bind(TEXT("sim_get_units_ptr")));
	StarSimFn::GetUnitsCount = reinterpret_cast<StarSimFn::FnGetCount>(Bind(TEXT("sim_get_units_count")));
	StarSimFn::GetProjPtr = reinterpret_cast<StarSimFn::FnGetFloatPtr>(Bind(TEXT("sim_get_projectiles_ptr")));
	StarSimFn::GetProjCount = reinterpret_cast<StarSimFn::FnGetCount>(Bind(TEXT("sim_get_projectiles_count")));
	StarSimFn::GetEventsPtr = reinterpret_cast<StarSimFn::FnGetFloatPtr>(Bind(TEXT("sim_get_events_ptr")));
	StarSimFn::GetEventsCount = reinterpret_cast<StarSimFn::FnGetCount>(Bind(TEXT("sim_get_events_count")));
	StarSimFn::GetZonesPtr = reinterpret_cast<StarSimFn::FnGetFloatPtr>(Bind(TEXT("sim_get_zones_ptr")));
	StarSimFn::GetZonesCount = reinterpret_cast<StarSimFn::FnGetCount>(Bind(TEXT("sim_get_zones_count")));
	StarSimFn::GetLinksPtr = reinterpret_cast<StarSimFn::FnGetFloatPtr>(Bind(TEXT("sim_get_links_ptr")));
	StarSimFn::GetLinksCount = reinterpret_cast<StarSimFn::FnGetCount>(Bind(TEXT("sim_get_links_count")));
	StarSimFn::GetBuildingsPtr = reinterpret_cast<StarSimFn::FnGetFloatPtr>(Bind(TEXT("sim_get_buildings_ptr")));
	StarSimFn::GetBuildingsCount = reinterpret_cast<StarSimFn::FnGetCount>(Bind(TEXT("sim_get_buildings_count")));
	StarSimFn::GetEconomyPtr = reinterpret_cast<StarSimFn::FnGetIntPtr>(Bind(TEXT("sim_get_economy_ptr")));
	StarSimFn::GetEconomyLen = reinterpret_cast<StarSimFn::FnGetCount>(Bind(TEXT("sim_get_economy_len")));
	StarSimFn::GetOrderQueuePtr = reinterpret_cast<StarSimFn::FnGetFloatPtr>(Bind(TEXT("sim_get_order_queue_ptr")));
	StarSimFn::GetOrderQueueCount = reinterpret_cast<StarSimFn::FnGetCount>(Bind(TEXT("sim_get_order_queue_count")));
	StarSimFn::GetStatsPtr = reinterpret_cast<StarSimFn::FnGetStatsPtr>(Bind(TEXT("sim_get_stats_ptr")));

	return StarSimFn::Step != nullptr && StarSimFn::GetUnitsPtr != nullptr;
}

void FStarSimNative::Unload()
{
	if (DllHandle != nullptr)
	{
		FPlatformProcess::FreeDllHandle(DllHandle);
		DllHandle = nullptr;
	}
}

bool FStarSimNative::IsLoaded() { return DllHandle != nullptr && StarSimFn::Step != nullptr; }

void FStarSimNative::InitMatchup(uint32 PF, uint32 EF, uint32 Seed) { if (StarSimFn::InitMatchup) StarSimFn::InitMatchup(PF, EF, Seed); }
void FStarSimNative::Step() { if (StarSimFn::Step) StarSimFn::Step(); }
float FStarSimNative::GetTerrainHeight(float X, float Y) { return StarSimFn::TerrainHeight ? StarSimFn::TerrainHeight(X, Y) : 0.f; }
void FStarSimNative::SetTuning(uint32 Id, float Val) { if (StarSimFn::SetTuning) StarSimFn::SetTuning(Id, Val); }
uint32* FStarSimNative::GetInputScratchPtr() { return StarSimFn::GetScratch ? StarSimFn::GetScratch() : nullptr; }
void FStarSimNative::CmdMove(uint32 T, uint32 C, float X, float Y) { if (StarSimFn::CmdMove) StarSimFn::CmdMove(T, C, X, Y); }
void FStarSimNative::CmdMoveQueued(uint32 T, uint32 C, float X, float Y, uint32 Q) { if (StarSimFn::CmdMoveQ) StarSimFn::CmdMoveQ(T, C, X, Y, Q); }
void FStarSimNative::CmdAttackMove(uint32 T, uint32 C, float X, float Y) { if (StarSimFn::CmdAttackMove) StarSimFn::CmdAttackMove(T, C, X, Y); }
void FStarSimNative::CmdAttackTarget(uint32 T, uint32 C, uint32 TargetId) { if (StarSimFn::CmdAttackTarget) StarSimFn::CmdAttackTarget(T, C, TargetId); }
void FStarSimNative::CmdStop(uint32 T, uint32 C) { if (StarSimFn::CmdStop) StarSimFn::CmdStop(T, C); }
void FStarSimNative::CmdHold(uint32 T, uint32 C) { if (StarSimFn::CmdHold) StarSimFn::CmdHold(T, C); }
void FStarSimNative::CmdPatrol(uint32 T, uint32 C, float X, float Y) { if (StarSimFn::CmdPatrol) StarSimFn::CmdPatrol(T, C, X, Y); }
void FStarSimNative::CmdAbility(uint32 T, uint32 C, float X, float Y) { if (StarSimFn::CmdAbility) StarSimFn::CmdAbility(T, C, X, Y); }
uint32 FStarSimNative::CmdTrain(uint32 T, uint32 K) { return StarSimFn::CmdTrain ? StarSimFn::CmdTrain(T, K) : 0; }
uint32 FStarSimNative::CmdTrainAt(uint32 T, uint32 K, uint32 B) { return StarSimFn::CmdTrainAt ? StarSimFn::CmdTrainAt(T, K, B) : 0; }
uint32 FStarSimNative::CmdCancelTrain(uint32 T, uint32 B, uint32 S) { return StarSimFn::CmdCancelTrain ? StarSimFn::CmdCancelTrain(T, B, S) : 0; }
uint32 FStarSimNative::CmdBuild(uint32 T, uint32 K, float X, float Y) { return StarSimFn::CmdBuild ? StarSimFn::CmdBuild(T, K, X, Y) : 0; }
uint32 FStarSimNative::CmdBuildWorkers(uint32 T, uint32 K, float X, float Y, uint32 C) { return StarSimFn::CmdBuildWorkers ? StarSimFn::CmdBuildWorkers(T, K, X, Y, C) : 0; }
uint32 FStarSimNative::CmdCancelBuild(uint32 T, uint32 B) { return StarSimFn::CmdCancelBuild ? StarSimFn::CmdCancelBuild(T, B) : 0; }
uint32 FStarSimNative::CmdResumeBuild(uint32 T, uint32 C, uint32 B) { return StarSimFn::CmdResumeBuild ? StarSimFn::CmdResumeBuild(T, C, B) : 0; }
uint32 FStarSimNative::CmdSetRally(uint32 T, uint32 B, float X, float Y, uint32 N) { return StarSimFn::CmdSetRally ? StarSimFn::CmdSetRally(T, B, X, Y, N) : 0; }
uint32 FStarSimNative::CmdUpgrade(uint32 T, uint32 U) { return StarSimFn::CmdUpgrade ? StarSimFn::CmdUpgrade(T, U) : 0; }
const float* FStarSimNative::GetUnitsPtr() { return StarSimFn::GetUnitsPtr ? StarSimFn::GetUnitsPtr() : nullptr; }
uint32 FStarSimNative::GetUnitsCount() { return StarSimFn::GetUnitsCount ? StarSimFn::GetUnitsCount() : 0; }
const float* FStarSimNative::GetProjectilesPtr() { return StarSimFn::GetProjPtr ? StarSimFn::GetProjPtr() : nullptr; }
uint32 FStarSimNative::GetProjectilesCount() { return StarSimFn::GetProjCount ? StarSimFn::GetProjCount() : 0; }
const float* FStarSimNative::GetEventsPtr() { return StarSimFn::GetEventsPtr ? StarSimFn::GetEventsPtr() : nullptr; }
uint32 FStarSimNative::GetEventsCount() { return StarSimFn::GetEventsCount ? StarSimFn::GetEventsCount() : 0; }
const float* FStarSimNative::GetZonesPtr() { return StarSimFn::GetZonesPtr ? StarSimFn::GetZonesPtr() : nullptr; }
uint32 FStarSimNative::GetZonesCount() { return StarSimFn::GetZonesCount ? StarSimFn::GetZonesCount() : 0; }
const float* FStarSimNative::GetLinksPtr() { return StarSimFn::GetLinksPtr ? StarSimFn::GetLinksPtr() : nullptr; }
uint32 FStarSimNative::GetLinksCount() { return StarSimFn::GetLinksCount ? StarSimFn::GetLinksCount() : 0; }
const float* FStarSimNative::GetBuildingsPtr() { return StarSimFn::GetBuildingsPtr ? StarSimFn::GetBuildingsPtr() : nullptr; }
uint32 FStarSimNative::GetBuildingsCount() { return StarSimFn::GetBuildingsCount ? StarSimFn::GetBuildingsCount() : 0; }
const int32* FStarSimNative::GetEconomyPtr() { return StarSimFn::GetEconomyPtr ? StarSimFn::GetEconomyPtr() : nullptr; }
uint32 FStarSimNative::GetEconomyLen() { return StarSimFn::GetEconomyLen ? StarSimFn::GetEconomyLen() : 0; }
const float* FStarSimNative::GetOrderQueuePtr() { return StarSimFn::GetOrderQueuePtr ? StarSimFn::GetOrderQueuePtr() : nullptr; }
uint32 FStarSimNative::GetOrderQueueCount() { return StarSimFn::GetOrderQueueCount ? StarSimFn::GetOrderQueueCount() : 0; }
const uint32* FStarSimNative::GetStatsPtr() { return StarSimFn::GetStatsPtr ? StarSimFn::GetStatsPtr() : nullptr; }
