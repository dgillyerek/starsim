#pragma once

#include "CoreMinimal.h"

/**
 * Dynamic C-ABI loader for our deterministic 60Hz Rust simulation (`sim_abi.dll`).
 * Exposes zero-allocation flat state buffers and RTS command ingestion to UE5.
 */
class STARSIM_API FStarSimNative
{
public:
	static constexpr int32 UnitStride = 21; // [20] = active harvest node id (0 if not attached)
	static constexpr int32 ProjStride = 10;
	static constexpr int32 EventStride = 8;
	static constexpr int32 ZoneStride = 6;
	static constexpr int32 LinkStride = 7;
	static constexpr int32 ResourceStride = 8;
	static constexpr int32 BuildingStride = 28; // [20]=construct progress, [21]=rally set, [22]=rally x, [23]=rally y, [24]=rally node, [25]=builder id, [26]=turret target, [27]=attack flash
	static constexpr int32 TrainQueueCap = 6;
	static constexpr int32 OrderQueueStride = 6;
	static constexpr int32 EconomyLen = 20; // [16]/[17]=supply used, [18]/[19]=supply cap

	/** BuildingKind values mirrored from sim-core (`#[repr(u8)]`). */
	static constexpr int32 BuildingCommandHQ = 0;
	static constexpr int32 BuildingSiphonPylon = 1;
	static constexpr int32 BuildingBloomTendril = 2;
	static constexpr int32 BuildingDropArmory = 3;
	static constexpr int32 BuildingStriderGantry = 4;
	static constexpr int32 BuildingChassisCompiler = 5;
	static constexpr int32 BuildingSingularityForge = 6;
	static constexpr int32 BuildingGestationPolyp = 7;
	static constexpr int32 BuildingChrysalisPit = 8;
	static constexpr int32 BuildingAxiomSentinel = 9;
	static constexpr int32 BuildingVanguardBastion = 10;
	static constexpr int32 BuildingXenovirSpine = 11;
	static constexpr int32 BuildingVanguardSupplyDepot = 12;
	static constexpr int32 BuildingAxiomSupplyCapacitor = 13;
	static constexpr int32 BuildingXenovirSupplyNode = 14;

	/** ResourceKind values mirrored from sim-core (`#[repr(u8)]`). */
	static constexpr int32 ResourceAlloy = 0;      // Ferrite Alloy
	static constexpr int32 ResourceFlux = 1;       // Plasma Flux
	static constexpr int32 ResourceResonance = 2;  // Resonance Crystal

	static bool Load();
	static void Unload();
	static bool IsLoaded();

	static void InitMatchup(uint32 PlayerFaction, uint32 EnemyFaction, uint32 Seed);
	static void Step();
	static float GetTerrainHeight(float X, float Y);
	static void SetTuning(uint32 ParamId, float Value);

	static uint32* GetInputScratchPtr();
	static void CmdMove(uint32 Team, uint32 Count, float X, float Y);
	static void CmdMoveQueued(uint32 Team, uint32 Count, float X, float Y, uint32 Queued);
	static void CmdAttackMove(uint32 Team, uint32 Count, float X, float Y);
	static void CmdAttackTarget(uint32 Team, uint32 Count, uint32 TargetId);
	static void CmdStop(uint32 Team, uint32 Count);
	static void CmdHold(uint32 Team, uint32 Count);
	static void CmdPatrol(uint32 Team, uint32 Count, float X, float Y);
	static void CmdAbility(uint32 Team, uint32 Count, float X, float Y);
	static uint32 CmdTrain(uint32 Team, uint32 UnitKind);
	static uint32 CmdTrainAt(uint32 Team, uint32 UnitKind, uint32 BuildingId);
	static uint32 CmdCancelTrain(uint32 Team, uint32 BuildingId, uint32 Slot);
	static uint32 CmdBuild(uint32 Team, uint32 BuildingKind, float X, float Y);
	static uint32 CmdBuildWorkers(uint32 Team, uint32 BuildingKind, float X, float Y, uint32 Count);
	static uint32 CmdCancelBuild(uint32 Team, uint32 BuildingId);
	static uint32 CmdResumeBuild(uint32 Team, uint32 Count, uint32 BuildingId);
	static uint32 CmdSetRally(uint32 Team, uint32 BuildingId, float X, float Y, uint32 NodeId);
	static uint32 CmdUpgrade(uint32 Team, uint32 UpgradeId);

	static const float* GetUnitsPtr();
	static uint32 GetUnitsCount();
	static const float* GetProjectilesPtr();
	static uint32 GetProjectilesCount();
	static const float* GetEventsPtr();
	static uint32 GetEventsCount();
	static const float* GetZonesPtr();
	static uint32 GetZonesCount();
	static const float* GetLinksPtr();
	static uint32 GetLinksCount();
	static const float* GetBuildingsPtr();
	static uint32 GetBuildingsCount();
	static const int32* GetEconomyPtr();
	static uint32 GetEconomyLen();
	static const float* GetOrderQueuePtr();
	static uint32 GetOrderQueueCount();
	static const uint32* GetStatsPtr();

private:
	static void* DllHandle;
};
