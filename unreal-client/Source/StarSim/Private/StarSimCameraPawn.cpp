#include "StarSimCameraPawn.h"
#include "Camera/CameraComponent.h"
#include "GameFramework/SpringArmComponent.h"

AStarSimCameraPawn::AStarSimCameraPawn()
{
	PrimaryActorTick.bCanEverTick = false;

	RootScene = CreateDefaultSubobject<USceneComponent>(TEXT("RootScene"));
	SetRootComponent(RootScene);

	SpringArm = CreateDefaultSubobject<USpringArmComponent>(TEXT("SpringArm"));
	SpringArm->SetupAttachment(RootScene);
	// Face North (-Y) -> South (+Y) view: Yaw = -90 puts camera on South side looking North,
	// or Yaw = -90 with Pitch = -60 aligns Screen-Right = +X (East), Screen-Down = +Y (South).
	SpringArm->SetRelativeRotation(FRotator(-60.f, -90.f, 0.f));
	// 28 sim units. Matches the web tactical camera so an HQ is ~20% of the view.
	SpringArm->TargetArmLength = 2800.f;
	SpringArm->bDoCollisionTest = false;
	SpringArm->bEnableCameraLag = true;
	SpringArm->CameraLagSpeed = 18.f;

	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(SpringArm);
	Camera->FieldOfView = 38.f;
}

void AStarSimCameraPawn::Pan(FVector2D DeltaCm)
{
	FVector Loc = GetActorLocation();
	Loc.X = FMath::Clamp(Loc.X + DeltaCm.X, -3000.f, 3000.f);
	Loc.Y = FMath::Clamp(Loc.Y + DeltaCm.Y, -2200.f, 2200.f);
	SetActorLocation(Loc);
}

void AStarSimCameraPawn::Zoom(float DeltaCm)
{
	SpringArm->TargetArmLength = FMath::Clamp(SpringArm->TargetArmLength + DeltaCm, 1100.f, 9500.f);
}

void AStarSimCameraPawn::CenterOnWorld(FVector WorldPos)
{
	SetActorLocation(FVector(
		FMath::Clamp(WorldPos.X, -3000.f, 3000.f),
		FMath::Clamp(WorldPos.Y, -2200.f, 2200.f),
		FMath::Clamp(WorldPos.Z, 0.f, 300.f)
	));
}

void AStarSimCameraPawn::ToggleShowcaseAngle(FVector FocusWorld)
{
	bShowcaseClose = !bShowcaseClose;
	if (bShowcaseClose)
	{
		SpringArm->TargetArmLength = 1550.f;
		SpringArm->SetRelativeRotation(FRotator(-32.f, -90.f, 0.f));
		CenterOnWorld(FocusWorld);
	}
	else
	{
		SpringArm->TargetArmLength = 2800.f;
		SpringArm->SetRelativeRotation(FRotator(-60.f, -90.f, 0.f));
		CenterOnWorld(FVector(0.f, 0.f, 80.f));
	}
}
