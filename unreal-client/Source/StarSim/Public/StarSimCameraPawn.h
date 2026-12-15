#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"
#include "StarSimCameraPawn.generated.h"

class USpringArmComponent;
class UCameraComponent;

/**
 * Overhead SC2-style tactical RTS camera pawn for Sector 09.
 */
UCLASS()
class STARSIM_API AStarSimCameraPawn : public APawn
{
	GENERATED_BODY()

public:
	AStarSimCameraPawn();

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Camera")
	TObjectPtr<USceneComponent> RootScene;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Camera")
	TObjectPtr<USpringArmComponent> SpringArm;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Camera")
	TObjectPtr<UCameraComponent> Camera;

	void Pan(FVector2D DeltaCm);
	void Zoom(float DeltaCm);
	void CenterOnWorld(FVector WorldPos);
	void ToggleShowcaseAngle(FVector FocusWorld);

private:
	bool bShowcaseClose = false;
};
