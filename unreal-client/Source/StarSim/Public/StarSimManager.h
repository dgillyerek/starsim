#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "StarSimManager.generated.h"

class UAnimSequence;
class UMaterialInstanceDynamic;
class UMaterialInterface;
class UNiagaraSystem;
class UPointLightComponent;
class USkeletalMesh;
class USkeletalMeshComponent;
class UStaticMesh;
class UStaticMeshComponent;

USTRUCT()
struct FUnitVisualPoolEntry
{
	GENERATED_BODY()

	UPROPERTY()
	TObjectPtr<AActor> Actor;

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> BodyMesh;

	UPROPERTY()
	TObjectPtr<USkeletalMeshComponent> SkelMesh;

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> RingMesh;

	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> RingMat;

	int32 Kind = -1;
	int32 Team = 0;
	int32 LastAnimState = -1;
};

USTRUCT()
struct FOverlayVisualEntry
{
	GENERATED_BODY()

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> Mesh;

	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> Mat;
};

USTRUCT()
struct FTransientVfxEntry
{
	GENERATED_BODY()

	UPROPERTY()
	TObjectPtr<AActor> Actor;

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> Mesh;

	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> Mat;

	UPROPERTY()
	TObjectPtr<UPointLightComponent> Light;

	float Age = 0.f;
	float Lifetime = 0.25f;
	FVector StartScale = FVector::OneVector;
	FVector EndScale = FVector::OneVector;
	float BaseIntensity = 6.f;
	float BaseLightIntensity = 0.f;
	bool bActive = false;
	int32 LightPoolIdx = -1;
};

/**
 * Coordinates the 60Hz deterministic Rust simulation inside Unreal Engine 5.9,
 * interpolating pooled unit Actors at 144+ FPS and rendering zones, mesh-links, and HDR/Niagara VFX.
 */
UCLASS()
class STARSIM_API AStarSimManager : public AActor
{
	GENERATED_BODY()

public:
	AStarSimManager();

	/** 0 = Vanguard (Humans), 1 = Axiom (AI Robots), 2 = Xenovir (Aliens) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim")
	int32 PlayerFaction = 0;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim")
	int32 EnemyFaction = 2;

	/** Optional high-poly Blueprint Actor overrides per UnitKind (0..9) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim")
	TMap<int32, TSubclassOf<AActor>> UnitActorClasses;

	/** Imported StaticMesh assets per UnitKind (0..9) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim")
	TMap<int32, TObjectPtr<UStaticMesh>> UnitStaticMeshes;

	/**
	 * Imported StaticMesh assets per BuildingKind
	 * (0=CommandHQ, 1=SiphonPylon, 2=BloomTendril, 3=DropArmory, 4=StriderGantry,
	 *  5=ChassisCompiler, 6=SingularityForge, 7=GestationPolyp, 8=ChrysalisPit,
	 *  9=AxiomSentinel, 10=VanguardBastion, 11=XenovirSpine,
	 *  12=VanguardSupplyDepot, 13=AxiomSupplyCapacitor, 14=XenovirSupplyNode).
	 * Vanguard GLBs: vanguard_hq_ares_lander, vanguard_t12_drop_armory, vanguard_t3_strider_gantry.
	 * Axiom/Xenovir production kinds occupy unique BuildingKind slots in this map.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim")
	TMap<int32, TObjectPtr<UStaticMesh>> BuildingStaticMeshes;

	/** Axiom Consensus Spire HQ (CommandHQ is shared BuildingKind 0 across factions). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim")
	TObjectPtr<UStaticMesh> AxiomHqStaticMesh;

	/** Xenovir Brood-Ark Heart HQ (CommandHQ is shared BuildingKind 0 across factions). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim")
	TObjectPtr<UStaticMesh> XenovirHqStaticMesh;

	/**
	 * Imported StaticMesh assets per ResourceKind
	 * (0=Alloy/Ferrite Alloy, 1=Flux/Plasma Flux, 2=Resonance/Resonance Crystal).
	 * GLBs: resource_ferrite_alloy, resource_plasma_flux, resource_resonance_crystal.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim")
	TMap<int32, TObjectPtr<UStaticMesh>> ResourceStaticMeshes;

	/** Optional rigged SkeletalMesh assets per UnitKind (0..9) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim")
	TMap<int32, TObjectPtr<USkeletalMesh>> UnitSkeletalMeshes;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim|Animation")
	TMap<int32, TObjectPtr<UAnimSequence>> UnitIdleAnims;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim|Animation")
	TMap<int32, TObjectPtr<UAnimSequence>> UnitWalkAnims;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim|Animation")
	TMap<int32, TObjectPtr<UAnimSequence>> UnitAttackAnims;

	/** Optional Niagara System overrides per SimEventKind (1..9) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim|VFX")
	TMap<int32, TObjectPtr<UNiagaraSystem>> EventNiagaraEffects;

	/** UE5 scale: 1 simulation unit == 100 cm (1 meter) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim")
	float SimUnitsToCm = 100.0f;

	UFUNCTION(BlueprintImplementableEvent, Category = "StarSim|VFX")
	void OnSimEventFired(int32 EventKind, int32 Team, FVector StartWorld, FVector EndWorld, float RadiusCm, float Value);

	UFUNCTION(BlueprintCallable, Category = "StarSim")
	void RestartMatchup(int32 NewPlayerFaction, int32 NewEnemyFaction, int32 Seed = 1337);

	UFUNCTION(BlueprintCallable, Category = "StarSim|Commands")
	void IssueMove(const TArray<int32>& UnitIds, FVector WorldLocation, int32 Team = 0);

	UFUNCTION(BlueprintCallable, Category = "StarSim|Commands")
	void IssueAttackMove(const TArray<int32>& UnitIds, FVector WorldLocation, int32 Team = 0);

	UFUNCTION(BlueprintCallable, Category = "StarSim|Commands")
	void IssueAttackTarget(const TArray<int32>& UnitIds, int32 TargetId, int32 Team = 0);

	UFUNCTION(BlueprintCallable, Category = "StarSim|Commands")
	void IssueStop(const TArray<int32>& UnitIds, int32 Team = 0);

	UFUNCTION(BlueprintCallable, Category = "StarSim|Commands")
	void IssueHold(const TArray<int32>& UnitIds, int32 Team = 0);

	UFUNCTION(BlueprintCallable, Category = "StarSim|Commands")
	void IssueAbility(const TArray<int32>& UnitIds, FVector WorldLocation, int32 Team = 0);

	void SetSelectedUnits(const TSet<int32>& InSelected);
	const TSet<int32>& GetSelectedUnits() const { return SelectedIds; }
	void SetSelectedBuilding(int32 BuildingId);
	int32 GetSelectedBuilding() const { return SelectedBuildingId; }
	int32 GetPlayerFaction() const { return PlayerFaction; }
	int32 GetEnemyFaction() const { return EnemyFaction; }

protected:
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaTime) override;

private:
	float Accumulator = 0.f;
	static constexpr float TickSec = 1.0f / 60.0f;

	UPROPERTY()
	TMap<int32, FUnitVisualPoolEntry> UnitPool;

	UPROPERTY()
	TObjectPtr<UStaticMesh> FallbackBodyMesh;

	UPROPERTY()
	TObjectPtr<UStaticMesh> RingDiscMesh;

	UPROPERTY()
	TObjectPtr<UStaticMesh> VfxSphereMesh;

	UPROPERTY()
	TObjectPtr<UStaticMesh> VfxCubeMesh;

	UPROPERTY()
	TObjectPtr<UMaterialInterface> VfxEmissiveBaseMat;

	UPROPERTY()
	TArray<FOverlayVisualEntry> ProjectilePool;

	UPROPERTY()
	TArray<FOverlayVisualEntry> ZonePool;

	UPROPERTY()
	TArray<FOverlayVisualEntry> LinkPool;

	UPROPERTY()
	TArray<FTransientVfxEntry> TransientVfx;

	UPROPERTY()
	TArray<TObjectPtr<UPointLightComponent>> VfxLightPool;

	int32 NextLightPoolIdx = 0;

	TSet<int32> SelectedIds;
	int32 SelectedBuildingId = -1;

	void EnsureDefaultMeshesLoaded();
	void SyncUnits(float Alpha);
	void RenderTacticalOverlays(float Alpha);
	void DispatchEvents();
	void UpdateTransientVfx(float DeltaTime);
	void ClearAllVfx();

	void SpawnTransientMeshVfx(
		UStaticMesh* MeshAsset,
		const FVector& Location,
		const FRotator& Rotation,
		const FVector& StartScale,
		const FVector& EndScale,
		const FLinearColor& Color,
		float Intensity,
		float Opacity,
		float Lifetime,
		float LightIntensity = 0.f,
		float LightRadius = 450.f);
	void SpawnBeamVfx(const FVector& StartW, const FVector& EndW, float ThicknessCm, const FLinearColor& Color, float Intensity, float Lifetime, bool bWithFlashLight = false);
	void SpawnRingVfx(const FVector& CenterW, float EndRadiusCm, const FLinearColor& Color, float Intensity, float Lifetime, bool bWithFlashLight = false);
	void SyncOverlayEntry(TArray<FOverlayVisualEntry>& Pool, int32 Index, UStaticMesh* MeshAsset, const FVector& Loc, const FRotator& Rot, const FVector& Scale, const FLinearColor& Color, float Intensity, float Opacity);
	void HideUnusedPool(TArray<FOverlayVisualEntry>& Pool, int32 ActiveCount);
};
