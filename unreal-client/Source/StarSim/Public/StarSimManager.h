#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "StarSimManager.generated.h"

class UStaticMesh;
class UStaticMeshComponent;
class UMaterialInstanceDynamic;

USTRUCT()
struct FUnitVisualPoolEntry
{
	GENERATED_BODY()

	UPROPERTY()
	TObjectPtr<AActor> Actor;

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> BodyMesh;

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> RingMesh;

	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> RingMat;

	int32 Kind = -1;
	int32 Team = 0;
};

/**
 * Coordinates the 60Hz deterministic Rust simulation inside Unreal Engine 5.9,
 * interpolating pooled unit Actors at 144+ FPS and rendering zones, mesh-links, and VFX hooks.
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

	TSet<int32> SelectedIds;

	void EnsureDefaultMeshesLoaded();
	void SyncUnits(float Alpha);
	void RenderTacticalOverlays(float Alpha);
	void DispatchEvents();
};
