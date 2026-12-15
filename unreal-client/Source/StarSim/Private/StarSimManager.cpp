#include "StarSimManager.h"
#include "StarSimNative.h"
#include "Components/StaticMeshComponent.h"
#include "DrawDebugHelpers.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"

static const TCHAR* GUnitMeshPaths[10] = {
	TEXT("/Game/Models/vanguard_ranger.vanguard_ranger"),
	TEXT("/Game/Models/vanguard_aegis.vanguard_aegis"),
	TEXT("/Game/Models/vanguard_valkyrie.vanguard_valkyrie"),
	TEXT("/Game/Models/axiom_vector.axiom_vector"),
	TEXT("/Game/Models/axiom_tessera.axiom_tessera"),
	TEXT("/Game/Models/axiom_weaver.axiom_weaver"),
	TEXT("/Game/Models/axiom_mite.axiom_mite"),
	TEXT("/Game/Models/xenovir_nyx.xenovir_nyx"),
	TEXT("/Game/Models/xenovir_vesper.xenovir_vesper"),
	TEXT("/Game/Models/xenovir_maw.xenovir_maw"),
};

AStarSimManager::AStarSimManager()
{
	PrimaryActorTick.bCanEverTick = true;
}

void AStarSimManager::BeginPlay()
{
	Super::BeginPlay();
	EnsureDefaultMeshesLoaded();
	if (FStarSimNative::Load())
	{
		RestartMatchup(PlayerFaction, EnemyFaction, 1337);
	}
}

void AStarSimManager::EnsureDefaultMeshesLoaded()
{
	if (!FallbackBodyMesh)
	{
		FallbackBodyMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	}
	if (!RingDiscMesh)
	{
		RingDiscMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	}
	for (int32 k = 0; k < 10; k++)
	{
		if (!UnitStaticMeshes.Contains(k) || !UnitStaticMeshes[k])
		{
			if (UStaticMesh* Loaded = LoadObject<UStaticMesh>(nullptr, GUnitMeshPaths[k]))
			{
				UnitStaticMeshes.Add(k, Loaded);
			}
		}
	}
}

void AStarSimManager::RestartMatchup(int32 NewPlayerFaction, int32 NewEnemyFaction, int32 Seed)
{
	PlayerFaction = FMath::Clamp(NewPlayerFaction, 0, 2);
	EnemyFaction = FMath::Clamp(NewEnemyFaction, 0, 2);
	Accumulator = 0.f;
	SelectedIds.Empty();

	for (auto& Pair : UnitPool)
	{
		if (Pair.Value.Actor)
		{
			Pair.Value.Actor->Destroy();
		}
	}
	UnitPool.Empty();

	FStarSimNative::InitMatchup(static_cast<uint32>(PlayerFaction), static_cast<uint32>(EnemyFaction), static_cast<uint32>(Seed));
	SyncUnits(1.0f);
}

void AStarSimManager::SetSelectedUnits(const TSet<int32>& InSelected)
{
	SelectedIds = InSelected;
}

void AStarSimManager::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	if (!FStarSimNative::IsLoaded())
	{
		return;
	}

	Accumulator += FMath::Min(DeltaTime, 0.1f);
	int32 Steps = 0;
	while (Accumulator >= TickSec && Steps < 4)
	{
		FStarSimNative::Step();
		DispatchEvents();
		Accumulator -= TickSec;
		Steps++;
	}

	const float Alpha = FMath::Clamp(Accumulator / TickSec, 0.0f, 1.0f);
	SyncUnits(Alpha);
	RenderTacticalOverlays(Alpha);
}

void AStarSimManager::SyncUnits(float Alpha)
{
	const uint32 Count = FStarSimNative::GetUnitsCount();
	const float* Data = FStarSimNative::GetUnitsPtr();
	if (!Data) return;

	TSet<int32> AliveIds;
	AliveIds.Reserve(Count);

	for (uint32 i = 0; i < Count; i++)
	{
		const int32 Off = i * FStarSimNative::UnitStride;
		const int32 Id = FMath::RoundToInt(Data[Off]);
		const int32 Team = FMath::RoundToInt(Data[Off + 1]);
		const int32 Kind = FMath::RoundToInt(Data[Off + 2]);
		const float X = Data[Off + 3];
		const float Y = Data[Off + 4];
		const float Z = Data[Off + 5];
		const float PX = Data[Off + 6];
		const float PY = Data[Off + 7];
		const float PZ = Data[Off + 8];
		const float FacingRad = Data[Off + 9];
		const float Radius = Data[Off + 12];

		AliveIds.Add(Id);

		FUnitVisualPoolEntry* Entry = UnitPool.Find(Id);
		if (Entry && (Entry->Kind != Kind || Entry->Team != Team))
		{
			if (Entry->Actor) Entry->Actor->Destroy();
			UnitPool.Remove(Id);
			Entry = nullptr;
		}

		if (!Entry)
		{
			FUnitVisualPoolEntry NewEntry;
			NewEntry.Kind = Kind;
			NewEntry.Team = Team;

			if (TSubclassOf<AActor>* ClassPtr = UnitActorClasses.Find(Kind); ClassPtr && *ClassPtr)
			{
				NewEntry.Actor = GetWorld()->SpawnActor<AActor>(*ClassPtr, FVector::ZeroVector, FRotator::ZeroRotator);
			}
			else
			{
				AActor* UnitActor = GetWorld()->SpawnActor<AActor>(AActor::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator);
				USceneComponent* Root = NewObject<USceneComponent>(UnitActor, TEXT("Root"));
				UnitActor->SetRootComponent(Root);
				Root->RegisterComponent();

				UStaticMeshComponent* BodyComp = NewObject<UStaticMeshComponent>(UnitActor, TEXT("BodyMesh"));
				UStaticMesh* MeshAsset = UnitStaticMeshes.FindRef(Kind);
				if (MeshAsset)
				{
					BodyComp->SetStaticMesh(MeshAsset);
				}
				else if (FallbackBodyMesh)
				{
					BodyComp->SetStaticMesh(FallbackBodyMesh);
					BodyComp->SetRelativeScale3D(FVector(Radius * 1.4f, Radius * 1.4f, 1.0f));
					BodyComp->SetRelativeLocation(FVector(0.f, 0.f, 50.f));
				}
				BodyComp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
				BodyComp->SetupAttachment(Root);
				BodyComp->RegisterComponent();

				UStaticMeshComponent* RingComp = NewObject<UStaticMeshComponent>(UnitActor, TEXT("RingMesh"));
				if (RingDiscMesh)
				{
					RingComp->SetStaticMesh(RingDiscMesh);
				}
				const float RingScale = Radius * 2.4f;
				RingComp->SetRelativeScale3D(FVector(RingScale, RingScale, 0.03f));
				RingComp->SetRelativeLocation(FVector(0.f, 0.f, 3.0f));
				RingComp->SetCastShadow(false);
				RingComp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
				RingComp->SetupAttachment(Root);
				RingComp->RegisterComponent();

				NewEntry.Actor = UnitActor;
				NewEntry.BodyMesh = BodyComp;
				NewEntry.RingMesh = RingComp;
			}

			Entry = &UnitPool.Add(Id, NewEntry);
		}

		if (Entry && Entry->Actor)
		{
			const float IX = FMath::Lerp(PX, X, Alpha) * SimUnitsToCm;
			const float IY = FMath::Lerp(PY, Y, Alpha) * SimUnitsToCm;
			const float IZ = FMath::Lerp(PZ, Z, Alpha) * SimUnitsToCm;
			Entry->Actor->SetActorLocation(FVector(IX, IY, IZ));
			Entry->Actor->SetActorRotation(FRotator(0.f, FMath::RadiansToDegrees(FacingRad), 0.f));

			if (Entry->RingMesh)
			{
				const bool bSel = SelectedIds.Contains(Id);
				Entry->RingMesh->SetVisibility(bSel || Team == 1);
				const float S = bSel ? (Radius * 2.55f) : (Radius * 1.85f);
				Entry->RingMesh->SetRelativeScale3D(FVector(S, S, 0.025f));
			}
		}
	}

	TArray<int32> DeadIds;
	for (const auto& Pair : UnitPool)
	{
		if (!AliveIds.Contains(Pair.Key))
		{
			DeadIds.Add(Pair.Key);
		}
	}
	for (int32 DeadId : DeadIds)
	{
		if (FUnitVisualPoolEntry* Dead = UnitPool.Find(DeadId))
		{
			if (Dead->Actor) Dead->Actor->Destroy();
		}
		UnitPool.Remove(DeadId);
	}
}

void AStarSimManager::RenderTacticalOverlays(float Alpha)
{
	UWorld* World = GetWorld();
	if (!World) return;

	// Draw selection circles cleanly at ground height
	const uint32 UCount = FStarSimNative::GetUnitsCount();
	const float* UData = FStarSimNative::GetUnitsPtr();
	if (UData)
	{
		for (uint32 i = 0; i < UCount; i++)
		{
			const int32 Off = i * FStarSimNative::UnitStride;
			const int32 Id = FMath::RoundToInt(UData[Off]);
			const int32 Team = FMath::RoundToInt(UData[Off + 1]);
			const float IX = FMath::Lerp(UData[Off + 6], UData[Off + 3], Alpha) * SimUnitsToCm;
			const float IY = FMath::Lerp(UData[Off + 7], UData[Off + 4], Alpha) * SimUnitsToCm;
			const float IZ = FMath::Lerp(UData[Off + 8], UData[Off + 5], Alpha) * SimUnitsToCm + 8.f;
			const float Rad = UData[Off + 12] * SimUnitsToCm;
			const bool bSel = SelectedIds.Contains(Id);

			const FColor Col = bSel ? FColor(70, 255, 145) : (Team == 0 ? FColor(60, 165, 255) : FColor(255, 70, 90));
			DrawDebugCircle(World, FVector(IX, IY, IZ), Rad * (bSel ? 1.35f : 1.05f), 20, Col, false, -1.f, 0, bSel ? 4.5f : 2.0f, FVector(1, 0, 0), FVector(0, 1, 0), false);
		}
	}

	// Projectiles
	const uint32 PCount = FStarSimNative::GetProjectilesCount();
	const float* PData = FStarSimNative::GetProjectilesPtr();
	if (PData)
	{
		for (uint32 i = 0; i < PCount; i++)
		{
			const int32 Off = i * FStarSimNative::ProjStride;
			const int32 Kind = FMath::RoundToInt(PData[Off + 2]);
			const float IX = FMath::Lerp(PData[Off + 6], PData[Off + 3], Alpha) * SimUnitsToCm;
			const float IY = FMath::Lerp(PData[Off + 7], PData[Off + 4], Alpha) * SimUnitsToCm;
			const float IZ = FMath::Lerp(PData[Off + 8], PData[Off + 5], Alpha) * SimUnitsToCm;
			const float Rad = PData[Off + 9] * SimUnitsToCm;
			const FColor Col = (Kind == 8) ? FColor(45, 245, 200) : FColor(80, 235, 255);
			DrawDebugSphere(World, FVector(IX, IY, IZ), Rad * 1.15f, 8, Col, false, -1.f, 0, 3.f);
		}
	}

	// Ground Zones (BioBloom, PhalanxAura, RelayAura)
	const uint32 ZCount = FStarSimNative::GetZonesCount();
	const float* ZData = FStarSimNative::GetZonesPtr();
	if (ZData)
	{
		for (uint32 i = 0; i < ZCount; i++)
		{
			const int32 Off = i * FStarSimNative::ZoneStride;
			const int32 ZKind = FMath::RoundToInt(ZData[Off]);
			const FVector Center(ZData[Off + 2] * SimUnitsToCm, ZData[Off + 3] * SimUnitsToCm, ZData[Off + 4] * SimUnitsToCm + 10.f);
			const float Rad = ZData[Off + 5] * SimUnitsToCm;
			const FColor Col = (ZKind == 0) ? FColor(185, 55, 255) : (ZKind == 1 ? FColor(60, 165, 255) : FColor(70, 245, 255));
			DrawDebugCircle(World, Center, Rad, 28, Col, false, -1.f, 0, 5.0f, FVector(1, 0, 0), FVector(0, 1, 0), false);
		}
	}

	// Axiom Mesh-Link Neural Tethers
	const uint32 LCount = FStarSimNative::GetLinksCount();
	const float* LData = FStarSimNative::GetLinksPtr();
	if (LData)
	{
		for (uint32 i = 0; i < LCount; i++)
		{
			const int32 Off = i * FStarSimNative::LinkStride;
			const int32 Team = FMath::RoundToInt(LData[Off]);
			const FVector A(LData[Off + 1] * SimUnitsToCm, LData[Off + 2] * SimUnitsToCm, LData[Off + 3] * SimUnitsToCm + 42.f);
			const FVector B(LData[Off + 4] * SimUnitsToCm, LData[Off + 5] * SimUnitsToCm, LData[Off + 6] * SimUnitsToCm + 42.f);
			const FColor Col = (Team == 0) ? FColor(64, 235, 255) : FColor(255, 185, 64);
			DrawDebugLine(World, A, B, Col, false, -1.f, 0, 2.5f);
		}
	}
}

void AStarSimManager::DispatchEvents()
{
	UWorld* World = GetWorld();
	const uint32 Count = FStarSimNative::GetEventsCount();
	const float* Data = FStarSimNative::GetEventsPtr();
	if (!Data || !World) return;

	for (uint32 i = 0; i < Count; i++)
	{
		const int32 Off = i * FStarSimNative::EventStride;
		const int32 Kind = FMath::RoundToInt(Data[Off]);
		const int32 Team = FMath::RoundToInt(Data[Off + 1]);
		const float X = Data[Off + 2];
		const float Y = Data[Off + 3];
		const float TX = Data[Off + 4];
		const float TY = Data[Off + 5];
		const float Rad = Data[Off + 6];
		const float Val = Data[Off + 7];

		const float Z0 = FStarSimNative::GetTerrainHeight(X, Y);
		const float Z1 = FStarSimNative::GetTerrainHeight(TX, TY);
		const FVector StartW(X * SimUnitsToCm, Y * SimUnitsToCm, Z0 * SimUnitsToCm + 55.f);
		const FVector EndW(TX * SimUnitsToCm, TY * SimUnitsToCm, Z1 * SimUnitsToCm + 55.f);

		if (Kind == 1) // ShotFired
		{
			const int32 UK = FMath::RoundToInt(Rad);
			if (UK <= 5 || UK == 8)
			{
				DrawDebugLine(World, StartW, EndW, Team == 0 ? FColor(125, 230, 255) : FColor(255, 145, 95), false, 0.08f, 0, 3.0f);
			}
		}
		else if (Kind == 7) // RailBeam
		{
			DrawDebugLine(World, StartW, EndW, Team == 0 ? FColor(80, 235, 255) : FColor(255, 95, 115), false, 0.25f, 0, 12.0f);
		}
		else if (Kind == 3 || Kind == 8 || Kind == 9) // Splash / EMP / BioNova
		{
			const FColor Col = (Kind == 8) ? FColor(80, 235, 255) : (Kind == 9 ? FColor(255, 60, 185) : FColor(45, 245, 200));
			DrawDebugCircle(World, StartW, Rad * SimUnitsToCm, 28, Col, false, 0.35f, 0, 8.0f, FVector(1, 0, 0), FVector(0, 1, 0), false);
		}

		OnSimEventFired(Kind, Team, StartW, EndW, Rad * SimUnitsToCm, Val);
	}
}

static uint32 WriteScratch(const TArray<int32>& UnitIds)
{
	uint32* Scratch = FStarSimNative::GetInputScratchPtr();
	if (!Scratch) return 0;
	const uint32 Count = FMath::Min<uint32>(UnitIds.Num(), 1024);
	for (uint32 i = 0; i < Count; i++)
	{
		Scratch[i] = static_cast<uint32>(UnitIds[i]);
	}
	return Count;
}

void AStarSimManager::IssueMove(const TArray<int32>& UnitIds, FVector WorldLocation, int32 Team)
{
	const uint32 C = WriteScratch(UnitIds);
	if (C > 0) FStarSimNative::CmdMove(Team, C, WorldLocation.X / SimUnitsToCm, WorldLocation.Y / SimUnitsToCm);
}

void AStarSimManager::IssueAttackMove(const TArray<int32>& UnitIds, FVector WorldLocation, int32 Team)
{
	const uint32 C = WriteScratch(UnitIds);
	if (C > 0) FStarSimNative::CmdAttackMove(Team, C, WorldLocation.X / SimUnitsToCm, WorldLocation.Y / SimUnitsToCm);
}

void AStarSimManager::IssueAttackTarget(const TArray<int32>& UnitIds, int32 TargetId, int32 Team)
{
	const uint32 C = WriteScratch(UnitIds);
	if (C > 0) FStarSimNative::CmdAttackTarget(Team, C, static_cast<uint32>(TargetId));
}

void AStarSimManager::IssueStop(const TArray<int32>& UnitIds, int32 Team)
{
	const uint32 C = WriteScratch(UnitIds);
	if (C > 0) FStarSimNative::CmdStop(Team, C);
}

void AStarSimManager::IssueHold(const TArray<int32>& UnitIds, int32 Team)
{
	const uint32 C = WriteScratch(UnitIds);
	if (C > 0) FStarSimNative::CmdHold(Team, C);
}

void AStarSimManager::IssueAbility(const TArray<int32>& UnitIds, FVector WorldLocation, int32 Team)
{
	const uint32 C = WriteScratch(UnitIds);
	if (C > 0) FStarSimNative::CmdAbility(Team, C, WorldLocation.X / SimUnitsToCm, WorldLocation.Y / SimUnitsToCm);
}
