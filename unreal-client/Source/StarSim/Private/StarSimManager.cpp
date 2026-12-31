#include "StarSimManager.h"
#include "StarSimNative.h"
#include "Animation/AnimSequence.h"
#include "Components/PointLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "DrawDebugHelpers.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "NiagaraFunctionLibrary.h"
#include "NiagaraSystem.h"

static const TCHAR* GUnitMeshPaths[19] = {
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
	TEXT("/Game/Models/vanguard_scavenger.vanguard_scavenger"),
	TEXT("/Game/Models/axiom_fabricator.axiom_fabricator"),
	TEXT("/Game/Models/xenovir_spore_forager.xenovir_spore_forager"),
	TEXT("/Game/Models/vanguard_vulcan.vanguard_vulcan"),
	TEXT("/Game/Models/vanguard_argus.vanguard_argus"),
	TEXT("/Game/Models/axiom_prism_obelisk.axiom_prism_obelisk"),
	TEXT("/Game/Models/axiom_sanctum_warden.axiom_sanctum_warden"),
	TEXT("/Game/Models/xenovir_veil_cantor.xenovir_veil_cantor"),
	TEXT("/Game/Models/xenovir_umbra_bombard.xenovir_umbra_bombard"),
};

/** BuildingKind -> imported production meshes (normalized GLB sources in Content/Models). */
static const TCHAR* GBuildingMeshPaths[15] = {
	TEXT("/Game/Models/vanguard_hq_ares_lander.vanguard_hq_ares_lander"),
	nullptr, // SiphonPylon (Axiom extractor)
	nullptr, // BloomTendril (Xenovir extractor)
	TEXT("/Game/Models/vanguard_t12_drop_armory.vanguard_t12_drop_armory"),
	TEXT("/Game/Models/vanguard_t3_strider_gantry.vanguard_t3_strider_gantry"),
	TEXT("/Game/Models/axiom_t12_chassis_compiler.axiom_t12_chassis_compiler"),
	TEXT("/Game/Models/axiom_t3_singularity_forge.axiom_t3_singularity_forge"),
	TEXT("/Game/Models/xenovir_t12_gestation_polyp.xenovir_t12_gestation_polyp"),
	TEXT("/Game/Models/xenovir_t3_chrysalis_pit.xenovir_t3_chrysalis_pit"),
	TEXT("/Game/Models/axiom_turret_sentinel.axiom_turret_sentinel"),
	TEXT("/Game/Models/vanguard_turret_bastion.vanguard_turret_bastion"),
	TEXT("/Game/Models/xenovir_turret_spine.xenovir_turret_spine"),
	TEXT("/Game/Models/vanguard_supply_depot.vanguard_supply_depot"),
	TEXT("/Game/Models/axiom_supply_capacitor.axiom_supply_capacitor"),
	TEXT("/Game/Models/xenovir_supply_node.xenovir_supply_node"),
};

/** ResourceKind -> imported normalized resource node meshes (Content/Models). */
static const TCHAR* GResourceMeshPaths[3] = {
	TEXT("/Game/Models/resource_ferrite_alloy.resource_ferrite_alloy"),
	TEXT("/Game/Models/resource_plasma_flux.resource_plasma_flux"),
	TEXT("/Game/Models/resource_resonance_crystal.resource_resonance_crystal"),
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
	if (!VfxSphereMesh)
	{
		VfxSphereMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	}
	if (!VfxCubeMesh)
	{
		VfxCubeMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	}
	if (!VfxEmissiveBaseMat)
	{
		VfxEmissiveBaseMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Materials/M_VFX_Emissive.M_VFX_Emissive"));
	}
	for (int32 k = 0; k < UE_ARRAY_COUNT(GUnitMeshPaths); k++)
	{
		if (!UnitStaticMeshes.Contains(k) || !UnitStaticMeshes[k])
		{
			if (UStaticMesh* Loaded = LoadObject<UStaticMesh>(nullptr, GUnitMeshPaths[k]))
			{
				UnitStaticMeshes.Add(k, Loaded);
			}
		}
	}
	if (VfxLightPool.Num() == 0)
	{
		for (int32 i = 0; i < 4; ++i)
		{
			UPointLightComponent* LightComp = NewObject<UPointLightComponent>(this);
			LightComp->SetIntensity(0.f);
			LightComp->SetCastShadows(false);
			LightComp->SetupAttachment(GetRootComponent());
			LightComp->RegisterComponent();
			VfxLightPool.Add(LightComp);
		}
	}
	for (int32 k = 0; k < 15; k++)
	{
		if (GBuildingMeshPaths[k] && (!BuildingStaticMeshes.Contains(k) || !BuildingStaticMeshes[k]))
		{
			if (UStaticMesh* Loaded = LoadObject<UStaticMesh>(nullptr, GBuildingMeshPaths[k]))
			{
				BuildingStaticMeshes.Add(k, Loaded);
			}
		}
	}
	if (!AxiomHqStaticMesh)
	{
		AxiomHqStaticMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Models/axiom_hq_consensus_spire.axiom_hq_consensus_spire"));
	}
	if (!XenovirHqStaticMesh)
	{
		XenovirHqStaticMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Models/xenovir_hq_brood_ark.xenovir_hq_brood_ark"));
	}
	for (int32 k = 0; k < 3; k++)
	{
		if (!ResourceStaticMeshes.Contains(k) || !ResourceStaticMeshes[k])
		{
			if (UStaticMesh* Loaded = LoadObject<UStaticMesh>(nullptr, GResourceMeshPaths[k]))
			{
				ResourceStaticMeshes.Add(k, Loaded);
			}
		}
	}
}

void AStarSimManager::ClearAllVfx()
{
	for (FTransientVfxEntry& V : TransientVfx)
	{
		V.bActive = false;
		V.LightPoolIdx = -1;
		if (V.Mesh) V.Mesh->SetVisibility(false);
	}
	for (UPointLightComponent* L : VfxLightPool)
	{
		if (L) L->SetIntensity(0.f);
	}
	HideUnusedPool(ProjectilePool, 0);
	HideUnusedPool(ZonePool, 0);
	HideUnusedPool(LinkPool, 0);
}

void AStarSimManager::RestartMatchup(int32 NewPlayerFaction, int32 NewEnemyFaction, int32 Seed)
{
	PlayerFaction = FMath::Clamp(NewPlayerFaction, 0, 2);
	EnemyFaction = FMath::Clamp(NewEnemyFaction, 0, 2);
	Accumulator = 0.f;
	SelectedIds.Empty();
	SelectedBuildingId = -1;
	ClearAllVfx();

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
	if (InSelected.Num() > 0)
	{
		SelectedBuildingId = -1;
	}
}

void AStarSimManager::SetSelectedBuilding(int32 BuildingId)
{
	SelectedBuildingId = BuildingId;
	if (BuildingId >= 0)
	{
		SelectedIds.Empty();
	}
}

void AStarSimManager::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	UpdateTransientVfx(DeltaTime);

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

void AStarSimManager::UpdateTransientVfx(float DeltaTime)
{
	for (FTransientVfxEntry& Entry : TransientVfx)
	{
		if (!Entry.bActive) continue;
		Entry.Age += DeltaTime;
		const float Alpha = FMath::Clamp(Entry.Age / FMath::Max(Entry.Lifetime, 0.001f), 0.f, 1.f);
		if (Alpha >= 1.f)
		{
			Entry.bActive = false;
			if (Entry.Mesh) Entry.Mesh->SetVisibility(false);
			if (Entry.LightPoolIdx >= 0 && Entry.LightPoolIdx < VfxLightPool.Num() && VfxLightPool[Entry.LightPoolIdx])
			{
				VfxLightPool[Entry.LightPoolIdx]->SetIntensity(0.f);
			}
			Entry.LightPoolIdx = -1;
			continue;
		}

		const float Fade = 1.f - Alpha;
		if (Entry.Mesh)
		{
			Entry.Mesh->SetWorldScale3D(FMath::Lerp(Entry.StartScale, Entry.EndScale, Alpha));
		}
		if (Entry.Mat)
		{
			Entry.Mat->SetScalarParameterValue(TEXT("Intensity"), Entry.BaseIntensity * Fade * Fade);
			Entry.Mat->SetScalarParameterValue(TEXT("Opacity"), Fade);
		}
		if (Entry.LightPoolIdx >= 0 && Entry.LightPoolIdx < VfxLightPool.Num() && VfxLightPool[Entry.LightPoolIdx])
		{
			VfxLightPool[Entry.LightPoolIdx]->SetIntensity(Entry.BaseLightIntensity * Fade);
		}
	}
}

void AStarSimManager::SpawnTransientMeshVfx(
	UStaticMesh* MeshAsset,
	const FVector& Location,
	const FRotator& Rotation,
	const FVector& StartScale,
	const FVector& EndScale,
	const FLinearColor& Color,
	float Intensity,
	float Opacity,
	float Lifetime,
	float LightIntensity,
	float LightRadius)
{
	if (!MeshAsset || !VfxEmissiveBaseMat) return;

	FTransientVfxEntry* Slot = nullptr;
	for (FTransientVfxEntry& Existing : TransientVfx)
	{
		if (!Existing.bActive)
		{
			Slot = &Existing;
			break;
		}
	}
	if (!Slot)
	{
		if (TransientVfx.Num() >= 96) return;
		UStaticMeshComponent* MeshComp = NewObject<UStaticMeshComponent>(this);
		MeshComp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		MeshComp->SetCastShadow(false);
		MeshComp->SetupAttachment(GetRootComponent());
		MeshComp->RegisterComponent();

		UMaterialInstanceDynamic* DynMat = UMaterialInstanceDynamic::Create(VfxEmissiveBaseMat, MeshComp);
		if (DynMat)
		{
			MeshComp->SetMaterial(0, DynMat);
		}

		FTransientVfxEntry NewEntry;
		NewEntry.Mesh = MeshComp;
		NewEntry.Mat = DynMat;
		const int32 NewIdx = TransientVfx.Add(NewEntry);
		Slot = &TransientVfx[NewIdx];
	}

	Slot->bActive = true;
	Slot->Age = 0.f;
	Slot->Lifetime = Lifetime;
	Slot->StartScale = StartScale;
	Slot->EndScale = EndScale;
	Slot->BaseIntensity = Intensity;
	Slot->BaseLightIntensity = LightIntensity;
	Slot->LightPoolIdx = -1;

	if (Slot->Mesh)
	{
		Slot->Mesh->SetStaticMesh(MeshAsset);
		Slot->Mesh->SetWorldLocationAndRotation(Location, Rotation);
		Slot->Mesh->SetWorldScale3D(StartScale);
		Slot->Mesh->SetVisibility(true);
	}
	if (Slot->Mat)
	{
		Slot->Mat->SetVectorParameterValue(TEXT("Color"), Color);
		Slot->Mat->SetScalarParameterValue(TEXT("Intensity"), Intensity);
		Slot->Mat->SetScalarParameterValue(TEXT("Opacity"), Opacity);
	}
	if (LightIntensity > 0.f && VfxLightPool.Num() > 0)
	{
		const int32 LIdx = (NextLightPoolIdx++) % VfxLightPool.Num();
		if (UPointLightComponent* LightComp = VfxLightPool[LIdx])
		{
			LightComp->SetWorldLocation(Location);
			LightComp->SetLightColor(Color);
			LightComp->SetIntensity(LightIntensity);
			LightComp->SetAttenuationRadius(LightRadius);
			Slot->LightPoolIdx = LIdx;
		}
	}
}

void AStarSimManager::SpawnBeamVfx(const FVector& StartW, const FVector& EndW, float ThicknessCm, const FLinearColor& Color, float Intensity, float Lifetime, bool bWithFlashLight)
{
	const FVector Delta = EndW - StartW;
	const float Len = Delta.Size();
	if (Len < 1.f) return;

	const FVector Mid = (StartW + EndW) * 0.5f;
	const FVector ScaleStart(Len / 100.f, ThicknessCm / 100.f, ThicknessCm / 100.f);
	const FVector ScaleEnd(Len / 100.f, (ThicknessCm * 0.15f) / 100.f, (ThicknessCm * 0.15f) / 100.f);
	SpawnTransientMeshVfx(VfxCubeMesh, Mid, Delta.Rotation(), ScaleStart, ScaleEnd, Color, Intensity, 0.95f, Lifetime, bWithFlashLight ? 8000.f : 0.f, 500.f);
}

void AStarSimManager::SpawnRingVfx(const FVector& CenterW, float EndRadiusCm, const FLinearColor& Color, float Intensity, float Lifetime, bool bWithFlashLight)
{
	const float R = FMath::Max(EndRadiusCm, 25.f);
	const FVector StartScale((R * 0.25f) / 50.f, (R * 0.25f) / 50.f, 0.08f);
	const FVector EndScale(R / 50.f, R / 50.f, 0.02f);
	SpawnTransientMeshVfx(RingDiscMesh, CenterW, FRotator::ZeroRotator, StartScale, EndScale, Color, Intensity, 0.78f, Lifetime, bWithFlashLight ? 12000.f : 0.f, R * 2.2f);
}

void AStarSimManager::SyncOverlayEntry(
	TArray<FOverlayVisualEntry>& Pool,
	int32 Index,
	UStaticMesh* MeshAsset,
	const FVector& Loc,
	const FRotator& Rot,
	const FVector& Scale,
	const FLinearColor& Color,
	float Intensity,
	float Opacity)
{
	if (!MeshAsset || !VfxEmissiveBaseMat) return;
	while (Pool.Num() <= Index)
	{
		UStaticMeshComponent* Comp = NewObject<UStaticMeshComponent>(this);
		Comp->SetStaticMesh(MeshAsset);
		Comp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Comp->SetCastShadow(false);
		Comp->SetupAttachment(GetRootComponent());
		Comp->RegisterComponent();

		UMaterialInstanceDynamic* DynMat = UMaterialInstanceDynamic::Create(VfxEmissiveBaseMat, Comp);
		if (DynMat)
		{
			Comp->SetMaterial(0, DynMat);
		}
		FOverlayVisualEntry NewEntry;
		NewEntry.Mesh = Comp;
		NewEntry.Mat = DynMat;
		Pool.Add(NewEntry);
	}

	FOverlayVisualEntry& Entry = Pool[Index];
	if (Entry.Mesh)
	{
		Entry.Mesh->SetVisibility(true);
		Entry.Mesh->SetWorldLocationAndRotation(Loc, Rot);
		Entry.Mesh->SetWorldScale3D(Scale);
	}
	if (Entry.Mat)
	{
		Entry.Mat->SetVectorParameterValue(TEXT("Color"), Color);
		Entry.Mat->SetScalarParameterValue(TEXT("Intensity"), Intensity);
		Entry.Mat->SetScalarParameterValue(TEXT("Opacity"), Opacity);
	}
}

void AStarSimManager::HideUnusedPool(TArray<FOverlayVisualEntry>& Pool, int32 ActiveCount)
{
	for (int32 i = ActiveCount; i < Pool.Num(); ++i)
	{
		if (Pool[i].Mesh)
		{
			Pool[i].Mesh->SetVisibility(false);
		}
	}
}

// Fit each imported GLB's horizontal extent to the SC2-relative target width used by the web client.
// Index matches UnitKind 0..18. Fallback spheres stay radius-scaled and are not in this table.
static const float GUnitVisualScale[19] = {
	1.349f, // Ranger        0.70 / 0.519
	1.089f, // Aegis         1.05 / 0.964
	1.311f, // Valkyrie      1.55 / 1.182
	0.268f, // VectorDrone   0.78 / 2.908
	1.071f, // Tessera       1.02 / 0.952
	1.066f, // NaniteWeaver  1.42 / 1.332
	0.391f, // RazorMite     0.42 / 1.074
	0.546f, // NyxLasher     0.74 / 1.355
	1.359f, // VesperSlinger 1.00 / 0.736
	0.653f, // MawLeviathan  1.62 / 2.481
	0.580f, // ScavengerRig  1.17 / 2.018
	0.823f, // Fabricator    1.14 / 1.386
	0.728f, // SporeForager  1.17 / 1.607
	0.620f, // Vulcan        2.05 / 3.308
	1.051f, // Argus         1.48 / 1.408
	1.335f, // PrismObelisk  1.22 / 0.914
	0.569f, // SanctumWarden 1.82 / 3.199
	0.867f, // VeilCantor    1.78 / 2.054
	0.439f, // UmbraBombard  2.22 / 5.062
};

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
		const int32 AnimState = FMath::RoundToInt(Data[Off + 13]);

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

				UStaticMeshComponent* BodyComp = nullptr;
				USkeletalMeshComponent* SkelComp = nullptr;
				if (USkeletalMesh* SkelAsset = UnitSkeletalMeshes.FindRef(Kind))
				{
					SkelComp = NewObject<USkeletalMeshComponent>(UnitActor, TEXT("SkelMesh"));
					SkelComp->SetSkeletalMesh(SkelAsset);
					SkelComp->SetAnimationMode(EAnimationMode::AnimationSingleNode);
					SkelComp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
					SkelComp->SetupAttachment(Root);
					SkelComp->RegisterComponent();
					if (Kind >= 0 && Kind < UE_ARRAY_COUNT(GUnitVisualScale))
					{
						SkelComp->SetRelativeScale3D(FVector(GUnitVisualScale[Kind]));
					}
				}
				else
				{
					BodyComp = NewObject<UStaticMeshComponent>(UnitActor, TEXT("BodyMesh"));
					UStaticMesh* MeshAsset = UnitStaticMeshes.FindRef(Kind);
					if (MeshAsset)
					{
						BodyComp->SetStaticMesh(MeshAsset);
						if (Kind >= 0 && Kind < UE_ARRAY_COUNT(GUnitVisualScale))
						{
							BodyComp->SetRelativeScale3D(FVector(GUnitVisualScale[Kind]));
						}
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
				}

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
				if (VfxEmissiveBaseMat)
				{
					NewEntry.RingMat = UMaterialInstanceDynamic::Create(VfxEmissiveBaseMat, RingComp);
					if (NewEntry.RingMat)
					{
						const FLinearColor TeamCol = (Team == 0) ? FLinearColor(0.2f, 0.95f, 1.0f) : FLinearColor(1.0f, 0.25f, 0.35f);
						NewEntry.RingMat->SetVectorParameterValue(TEXT("Color"), TeamCol);
						NewEntry.RingMat->SetScalarParameterValue(TEXT("Intensity"), 2.5f);
						NewEntry.RingMat->SetScalarParameterValue(TEXT("Opacity"), 0.55f);
						RingComp->SetMaterial(0, NewEntry.RingMat);
					}
				}
				RingComp->SetVisibility(false);
				RingComp->SetupAttachment(Root);
				RingComp->RegisterComponent();

				NewEntry.Actor = UnitActor;
				NewEntry.BodyMesh = BodyComp;
				NewEntry.SkelMesh = SkelComp;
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

			if (Entry->SkelMesh && Entry->LastAnimState != AnimState)
			{
				UAnimSequence* TargetAnim = nullptr;
				if (AnimState == 2)
				{
					TargetAnim = UnitAttackAnims.FindRef(Kind);
				}
				else if (AnimState == 1)
				{
					TargetAnim = UnitWalkAnims.FindRef(Kind);
				}
				if (!TargetAnim)
				{
					TargetAnim = UnitIdleAnims.FindRef(Kind);
				}
				if (TargetAnim)
				{
					Entry->SkelMesh->PlayAnimation(TargetAnim, true);
				}
				Entry->LastAnimState = AnimState;
			}

			if (Entry->RingMesh)
			{
				const bool bSel = SelectedIds.Contains(Id);
				Entry->RingMesh->SetVisibility(bSel);
				if (bSel)
				{
					const float S = Radius * 2.55f;
					Entry->RingMesh->SetRelativeScale3D(FVector(S, S, 0.025f));
					if (Entry->RingMat)
					{
						Entry->RingMat->SetVectorParameterValue(TEXT("Color"), FLinearColor(0.25f, 1.0f, 0.55f));
						Entry->RingMat->SetScalarParameterValue(TEXT("Intensity"), 4.0f);
					}
				}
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

	const bool bHasHologramVfx = (VfxEmissiveBaseMat != nullptr);

	// Subtle ground selection circles
	const uint32 UCount = FStarSimNative::GetUnitsCount();
	const float* UData = FStarSimNative::GetUnitsPtr();
	if (UData)
	{
		for (uint32 i = 0; i < UCount; i++)
		{
			const int32 Off = i * FStarSimNative::UnitStride;
			const int32 Id = FMath::RoundToInt(UData[Off]);
			const int32 Team = FMath::RoundToInt(UData[Off + 1]);
			const bool bSel = SelectedIds.Contains(Id);
			if (!bSel && bHasHologramVfx) continue;

			const float IX = FMath::Lerp(UData[Off + 6], UData[Off + 3], Alpha) * SimUnitsToCm;
			const float IY = FMath::Lerp(UData[Off + 7], UData[Off + 4], Alpha) * SimUnitsToCm;
			const float IZ = FMath::Lerp(UData[Off + 8], UData[Off + 5], Alpha) * SimUnitsToCm + 8.f;
			const float Rad = UData[Off + 12] * SimUnitsToCm;
			const FColor Col = bSel ? FColor(70, 255, 145) : (Team == 0 ? FColor(60, 165, 255) : FColor(255, 70, 90));
			DrawDebugCircle(World, FVector(IX, IY, IZ), Rad * (bSel ? 1.35f : 1.05f), 20, Col, false, -1.f, 0, bSel ? 3.5f : 1.5f, FVector(1, 0, 0), FVector(0, 1, 0), false);
		}
	}

	// Building ground rings stay hidden unless that specific building is selected.
	if (SelectedBuildingId >= 0)
	{
		const uint32 BCount = FStarSimNative::GetBuildingsCount();
		const float* BData = FStarSimNative::GetBuildingsPtr();
		if (BData)
		{
			for (uint32 i = 0; i < BCount; i++)
			{
				const int32 Off = i * FStarSimNative::BuildingStride;
				const int32 Id = FMath::RoundToInt(BData[Off]);
				if (Id != SelectedBuildingId) continue;
				const float BX = BData[Off + 4] * SimUnitsToCm;
				const float BY = BData[Off + 5] * SimUnitsToCm;
				const float BZ = BData[Off + 6] * SimUnitsToCm + 8.f;
				const float Rad = BData[Off + 7] * SimUnitsToCm;
				DrawDebugCircle(World, FVector(BX, BY, BZ), Rad * 1.12f, 28, FColor(70, 255, 145), false, -1.f, 0, 3.5f, FVector(1, 0, 0), FVector(0, 1, 0), false);
				break;
			}
		}
	}

	// Projectiles
	const uint32 PCount = FStarSimNative::GetProjectilesCount();
	const float* PData = FStarSimNative::GetProjectilesPtr();
	int32 ActiveProj = 0;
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
			const FVector Loc(IX, IY, IZ);

			if (bHasHologramVfx)
			{
				const FLinearColor Col = (Kind == 8) ? FLinearColor(0.25f, 1.0f, 0.72f) : FLinearColor(0.25f, 0.92f, 1.0f);
				const float S = FMath::Max(Rad * 1.4f, 14.f) / 50.f;
				SyncOverlayEntry(ProjectilePool, ActiveProj++, VfxSphereMesh, Loc, FRotator::ZeroRotator, FVector(S), Col, 8.5f, 0.95f);
			}
			else
			{
				const FColor Col = (Kind == 8) ? FColor(45, 245, 200) : FColor(80, 235, 255);
				DrawDebugSphere(World, Loc, Rad * 1.15f, 8, Col, false, -1.f, 0, 3.f);
			}
		}
	}
	HideUnusedPool(ProjectilePool, ActiveProj);

	// Ground Zones (BioBloom, PhalanxAura, RelayAura)
	const uint32 ZCount = FStarSimNative::GetZonesCount();
	const float* ZData = FStarSimNative::GetZonesPtr();
	int32 ActiveZones = 0;
	if (ZData)
	{
		for (uint32 i = 0; i < ZCount; i++)
		{
			const int32 Off = i * FStarSimNative::ZoneStride;
			const int32 ZKind = FMath::RoundToInt(ZData[Off]);
			const FVector Center(ZData[Off + 2] * SimUnitsToCm, ZData[Off + 3] * SimUnitsToCm, ZData[Off + 4] * SimUnitsToCm + 8.f);
			const float Rad = ZData[Off + 5] * SimUnitsToCm;

			if (bHasHologramVfx)
			{
				const FLinearColor Col = (ZKind == 0) ? FLinearColor(0.78f, 0.22f, 1.0f) : (ZKind == 1 ? FLinearColor(0.22f, 0.65f, 1.0f) : FLinearColor(0.25f, 0.95f, 1.0f));
				const float S = Rad / 50.f;
				SyncOverlayEntry(ZonePool, ActiveZones++, RingDiscMesh, Center, FRotator::ZeroRotator, FVector(S, S, 0.02f), Col, 2.4f, 0.22f);
			}
			else
			{
				const FColor Col = (ZKind == 0) ? FColor(185, 55, 255) : (ZKind == 1 ? FColor(60, 165, 255) : FColor(70, 245, 255));
				DrawDebugCircle(World, Center, Rad, 28, Col, false, -1.f, 0, 5.0f, FVector(1, 0, 0), FVector(0, 1, 0), false);
			}
		}
	}
	HideUnusedPool(ZonePool, ActiveZones);

	// Axiom Mesh-Link Neural Tethers
	const uint32 LCount = FStarSimNative::GetLinksCount();
	const float* LData = FStarSimNative::GetLinksPtr();
	int32 ActiveLinks = 0;
	if (LData)
	{
		for (uint32 i = 0; i < LCount; i++)
		{
			const int32 Off = i * FStarSimNative::LinkStride;
			const int32 Team = FMath::RoundToInt(LData[Off]);
			const FVector A(LData[Off + 1] * SimUnitsToCm, LData[Off + 2] * SimUnitsToCm, LData[Off + 3] * SimUnitsToCm + 42.f);
			const FVector B(LData[Off + 4] * SimUnitsToCm, LData[Off + 5] * SimUnitsToCm, LData[Off + 6] * SimUnitsToCm + 42.f);

			if (bHasHologramVfx)
			{
				const FVector Delta = B - A;
				const float Len = Delta.Size();
				if (Len >= 1.f)
				{
					const FLinearColor Col = (Team == 0) ? FLinearColor(0.22f, 0.92f, 1.0f) : FLinearColor(1.0f, 0.72f, 0.22f);
					SyncOverlayEntry(LinkPool, ActiveLinks++, VfxCubeMesh, (A + B) * 0.5f, Delta.Rotation(), FVector(Len / 100.f, 0.04f, 0.04f), Col, 4.5f, 0.55f);
				}
			}
			else
			{
				const FColor Col = (Team == 0) ? FColor(64, 235, 255) : FColor(255, 185, 64);
				DrawDebugLine(World, A, B, Col, false, -1.f, 0, 2.5f);
			}
		}
	}
	HideUnusedPool(LinkPool, ActiveLinks);
}

void AStarSimManager::DispatchEvents()
{
	UWorld* World = GetWorld();
	const uint32 Count = FStarSimNative::GetEventsCount();
	const float* Data = FStarSimNative::GetEventsPtr();
	if (!Data || !World) return;

	const bool bHasVfxMat = (VfxEmissiveBaseMat != nullptr);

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

		if (TObjectPtr<UNiagaraSystem>* NiagPtr = EventNiagaraEffects.Find(Kind); NiagPtr && *NiagPtr)
		{
			UNiagaraFunctionLibrary::SpawnSystemAtLocation(World, *NiagPtr, StartW, (EndW - StartW).Rotation());
		}

		if (bHasVfxMat)
		{
			const FLinearColor TeamBeamCol = (Team == 0) ? FLinearColor(0.38f, 0.92f, 1.0f) : FLinearColor(1.0f, 0.45f, 0.22f);
			if (Kind == 1) // ShotFired
			{
				const int32 UK = FMath::RoundToInt(Rad);
				if (UK <= 5 || UK == 8)
				{
					SpawnBeamVfx(StartW, EndW, 6.0f, TeamBeamCol, 7.5f, 0.09f);
				}
			}
			else if (Kind == 2) // HitImpact
			{
				SpawnTransientMeshVfx(VfxSphereMesh, StartW, FRotator::ZeroRotator, FVector(0.18f), FVector(0.45f), TeamBeamCol, 8.0f, 0.9f, 0.12f);
			}
			else if (Kind == 3 || Kind == 8 || Kind == 9) // Splash / EMP / BioNova
			{
				const FLinearColor RingCol = (Kind == 8) ? FLinearColor(0.22f, 0.92f, 1.0f) : (Kind == 9 ? FLinearColor(1.0f, 0.2f, 0.72f) : FLinearColor(0.2f, 1.0f, 0.78f));
				SpawnRingVfx(StartW - FVector(0.f, 0.f, 35.f), Rad * SimUnitsToCm, RingCol, 9.0f, 0.42f, true);
			}
			else if (Kind == 4) // UnitDied
			{
				const FLinearColor DieCol = (Team == 0) ? FLinearColor(0.35f, 0.85f, 1.0f) : FLinearColor(1.0f, 0.35f, 0.2f);
				SpawnTransientMeshVfx(VfxSphereMesh, StartW, FRotator::ZeroRotator, FVector(0.35f), FVector(1.45f), DieCol, 12.0f, 0.95f, 0.40f, 14000.f, 600.f);
			}
			else if (Kind == 5 || Kind == 6) // DashOrBuff / PounceOrShift
			{
				SpawnRingVfx(StartW - FVector(0.f, 0.f, 35.f), 115.f, TeamBeamCol, 6.5f, 0.28f);
			}
			else if (Kind == 7) // RailBeam
			{
				const FLinearColor RailCol = (Team == 0) ? FLinearColor(0.28f, 0.95f, 1.0f) : FLinearColor(1.0f, 0.25f, 0.35f);
				SpawnBeamVfx(StartW, EndW, 20.0f, RailCol, 14.0f, 0.30f, true);
			}
		}
		else
		{
			if (Kind == 1)
			{
				const int32 UK = FMath::RoundToInt(Rad);
				if (UK <= 5 || UK == 8)
				{
					DrawDebugLine(World, StartW, EndW, Team == 0 ? FColor(125, 230, 255) : FColor(255, 145, 95), false, 0.08f, 0, 3.0f);
				}
			}
			else if (Kind == 7)
			{
				DrawDebugLine(World, StartW, EndW, Team == 0 ? FColor(80, 235, 255) : FColor(255, 95, 115), false, 0.25f, 0, 12.0f);
			}
			else if (Kind == 3 || Kind == 8 || Kind == 9)
			{
				const FColor Col = (Kind == 8) ? FColor(80, 235, 255) : (Kind == 9 ? FColor(255, 60, 185) : FColor(45, 245, 200));
				DrawDebugCircle(World, StartW, Rad * SimUnitsToCm, 28, Col, false, 0.35f, 0, 8.0f, FVector(1, 0, 0), FVector(0, 1, 0), false);
			}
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
