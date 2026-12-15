#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "StarSimPlayerController.generated.h"

class AStarSimManager;

/**
 * Full SC2-responsive RTS PlayerController for Unreal Engine 5.9:
 * - Left-click & Left-drag marquee box selection ('Q' select all)
 * - Right-click Move / Focus-Fire Enemy
 * - 'A' Attack-Move, 'S' Stop, 'H' Hold, 'E' Race Ability, 'Z' Showcase Close-Up, 'Space' Restart
 * - 1/2/3 Your Race, F1/F2/F3 Enemy Race, Arrow keys / Mid-Drag Pan & Scroll Wheel Zoom
 */
UCLASS()
class STARSIM_API AStarSimPlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	AStarSimPlayerController();

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim|Camera")
	float CameraPanSpeed = 3800.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "StarSim|Camera")
	float ZoomStep = 380.f;

	bool bIsDraggingBox = false;
	FVector2D DragStartScreen = FVector2D::ZeroVector;
	FVector2D DragCurrentScreen = FVector2D::ZeroVector;
	bool bAttackMoveArmed = false;

protected:
	virtual void BeginPlay() override;
	virtual void SetupInputComponent() override;
	virtual void PlayerTick(float DeltaTime) override;

private:
	UPROPERTY()
	TObjectPtr<AStarSimManager> SimManager;

	TSet<int32> SelectedUnitIds;
	bool bIsMidPanning = false;
	FVector2D MidPanLast = FVector2D::ZeroVector;

	void OnLeftPressed();
	void OnLeftReleased();
	void OnRightPressed();
	void OnMidPressed();
	void OnMidReleased();
	void OnArmAttackMove();
	void OnStopOrder();
	void OnHoldOrder();
	void OnTriggerAbility();
	void OnToggleShowcase();
	void OnRestartMatch();
	void OnZoomIn();
	void OnZoomOut();
	void OnSelectAll();

	void OnPlayerRace0() { SetPlayerRace(0); }
	void OnPlayerRace1() { SetPlayerRace(1); }
	void OnPlayerRace2() { SetPlayerRace(2); }
	void OnEnemyRace0() { SetEnemyRace(0); }
	void OnEnemyRace1() { SetEnemyRace(1); }
	void OnEnemyRace2() { SetEnemyRace(2); }

	void SetPlayerRace(int32 FactionId);
	void SetEnemyRace(int32 FactionId);

	bool RaycastGround(FVector& OutWorld) const;
	int32 PickUnitNearWorld(const FVector& WorldPos, int32 TeamFilter) const;
	void SyncSelectionToManager();
	AStarSimManager* FindSimManager() const;
};
