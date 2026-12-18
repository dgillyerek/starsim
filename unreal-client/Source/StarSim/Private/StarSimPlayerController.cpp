#include "StarSimPlayerController.h"
#include "StarSimCameraPawn.h"
#include "StarSimManager.h"
#include "StarSimNative.h"
#include "DrawDebugHelpers.h"
#include "EngineUtils.h"
#include "Engine/World.h"

AStarSimPlayerController::AStarSimPlayerController()
{
	bShowMouseCursor = true;
	bEnableClickEvents = true;
	bEnableMouseOverEvents = true;
}

void AStarSimPlayerController::BeginPlay()
{
	Super::BeginPlay();
	FInputModeGameAndUI InputMode;
	InputMode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	InputMode.SetHideCursorDuringCapture(false);
	SetInputMode(InputMode);

	SimManager = FindSimManager();
	SelectedUnitIds.Empty();
	SyncSelectionToManager();
}

void AStarSimPlayerController::SetupInputComponent()
{
	Super::SetupInputComponent();
	if (!InputComponent) return;

	InputComponent->BindKey(EKeys::LeftMouseButton, IE_Pressed, this, &AStarSimPlayerController::OnLeftPressed);
	InputComponent->BindKey(EKeys::LeftMouseButton, IE_Released, this, &AStarSimPlayerController::OnLeftReleased);
	InputComponent->BindKey(EKeys::RightMouseButton, IE_Pressed, this, &AStarSimPlayerController::OnRightPressed);
	InputComponent->BindKey(EKeys::MiddleMouseButton, IE_Pressed, this, &AStarSimPlayerController::OnMidPressed);
	InputComponent->BindKey(EKeys::MiddleMouseButton, IE_Released, this, &AStarSimPlayerController::OnMidReleased);

	InputComponent->BindKey(EKeys::A, IE_Pressed, this, &AStarSimPlayerController::OnArmAttackMove);
	InputComponent->BindKey(EKeys::S, IE_Pressed, this, &AStarSimPlayerController::OnStopOrder);
	InputComponent->BindKey(EKeys::H, IE_Pressed, this, &AStarSimPlayerController::OnHoldOrder);
	InputComponent->BindKey(EKeys::E, IE_Pressed, this, &AStarSimPlayerController::OnTriggerAbility);
	InputComponent->BindKey(EKeys::Z, IE_Pressed, this, &AStarSimPlayerController::OnToggleShowcase);
	InputComponent->BindKey(EKeys::Q, IE_Pressed, this, &AStarSimPlayerController::OnSelectAll);
	InputComponent->BindKey(EKeys::SpaceBar, IE_Pressed, this, &AStarSimPlayerController::OnRestartMatch);
	InputComponent->BindKey(EKeys::MouseScrollUp, IE_Pressed, this, &AStarSimPlayerController::OnZoomIn);
	InputComponent->BindKey(EKeys::MouseScrollDown, IE_Pressed, this, &AStarSimPlayerController::OnZoomOut);

	InputComponent->BindKey(EKeys::One, IE_Pressed, this, &AStarSimPlayerController::OnPlayerRace0);
	InputComponent->BindKey(EKeys::Two, IE_Pressed, this, &AStarSimPlayerController::OnPlayerRace1);
	InputComponent->BindKey(EKeys::Three, IE_Pressed, this, &AStarSimPlayerController::OnPlayerRace2);
	InputComponent->BindKey(EKeys::F1, IE_Pressed, this, &AStarSimPlayerController::OnEnemyRace0);
	InputComponent->BindKey(EKeys::F2, IE_Pressed, this, &AStarSimPlayerController::OnEnemyRace1);
	InputComponent->BindKey(EKeys::F3, IE_Pressed, this, &AStarSimPlayerController::OnEnemyRace2);
}

void AStarSimPlayerController::PlayerTick(float DeltaTime)
{
	Super::PlayerTick(DeltaTime);

	if (AStarSimCameraPawn* CamPawn = Cast<AStarSimCameraPawn>(GetPawn()))
	{
		FVector2D Delta = FVector2D::ZeroVector;
		if (IsInputKeyDown(EKeys::Left)) Delta.X -= 1.f;
		if (IsInputKeyDown(EKeys::Right)) Delta.X += 1.f;
		if (IsInputKeyDown(EKeys::Up)) Delta.Y -= 1.f;
		if (IsInputKeyDown(EKeys::Down)) Delta.Y += 1.f;
		if (!Delta.IsNearlyZero())
		{
			CamPawn->Pan(Delta.GetSafeNormal() * CameraPanSpeed * DeltaTime);
		}

		if (bIsMidPanning)
		{
			FVector2D CurMouse;
			if (GetMousePosition(CurMouse.X, CurMouse.Y))
			{
				const FVector2D Diff = CurMouse - MidPanLast;
				MidPanLast = CurMouse;
				CamPawn->Pan(FVector2D(-Diff.X * 6.5f, -Diff.Y * 6.5f));
			}
		}
	}

	if (bIsDraggingBox)
	{
		GetMousePosition(DragCurrentScreen.X, DragCurrentScreen.Y);
	}
}

void AStarSimPlayerController::OnLeftPressed()
{
	if (!SimManager) SimManager = FindSimManager();

	if (bAttackMoveArmed)
	{
		FVector HitPos;
		if (RaycastGround(HitPos) && SimManager && SelectedUnitIds.Num() > 0)
		{
			const int32 EnemyId = PickUnitNearWorld(HitPos, 1);
			if (EnemyId >= 0)
			{
				SimManager->IssueAttackTarget(SelectedUnitIds.Array(), EnemyId, 0);
			}
			else
			{
				SimManager->IssueAttackMove(SelectedUnitIds.Array(), HitPos, 0);
				DrawDebugCircle(GetWorld(), HitPos + FVector(0, 0, 14), 85.f, 20, FColor(255, 70, 90), false, 0.35f, 0, 6.f, FVector(1, 0, 0), FVector(0, 1, 0), false);
			}
		}
		bAttackMoveArmed = false;
		return;
	}

	GetMousePosition(DragStartScreen.X, DragStartScreen.Y);
	DragCurrentScreen = DragStartScreen;
	bIsDraggingBox = true;
}

void AStarSimPlayerController::OnLeftReleased()
{
	if (!bIsDraggingBox) return;
	bIsDraggingBox = false;
	GetMousePosition(DragCurrentScreen.X, DragCurrentScreen.Y);

	const float DragDist = FVector2D::Distance(DragStartScreen, DragCurrentScreen);
	const bool bShift = IsInputKeyDown(EKeys::LeftShift) || IsInputKeyDown(EKeys::RightShift);
	if (!bShift)
	{
		SelectedUnitIds.Empty();
	}

	if (DragDist > 8.f)
	{
		const float MinX = FMath::Min(DragStartScreen.X, DragCurrentScreen.X);
		const float MaxX = FMath::Max(DragStartScreen.X, DragCurrentScreen.X);
		const float MinY = FMath::Min(DragStartScreen.Y, DragCurrentScreen.Y);
		const float MaxY = FMath::Max(DragStartScreen.Y, DragCurrentScreen.Y);

		const uint32 Count = FStarSimNative::GetUnitsCount();
		const float* Data = FStarSimNative::GetUnitsPtr();
		const float Scale = SimManager ? SimManager->SimUnitsToCm : 100.f;
		if (Data)
		{
			for (uint32 i = 0; i < Count; i++)
			{
				const int32 Off = i * FStarSimNative::UnitStride;
				if (FMath::RoundToInt(Data[Off + 1]) != 0) continue;
				const FVector W(Data[Off + 3] * Scale, Data[Off + 4] * Scale, Data[Off + 5] * Scale + 40.f);
				FVector2D Scr;
				if (ProjectWorldLocationToScreen(W, Scr))
				{
					if (Scr.X >= MinX && Scr.X <= MaxX && Scr.Y >= MinY && Scr.Y <= MaxY)
					{
						SelectedUnitIds.Add(FMath::RoundToInt(Data[Off]));
					}
				}
			}
		}
	}
	else
	{
		FVector HitPos;
		if (RaycastGround(HitPos))
		{
			const int32 Picked = PickUnitNearWorld(HitPos, 0);
			if (Picked >= 0)
			{
				SelectedUnitIds.Add(Picked);
			}
		}
	}

	SyncSelectionToManager();
}

void AStarSimPlayerController::OnRightPressed()
{
	if (bAttackMoveArmed)
	{
		bAttackMoveArmed = false;
		return;
	}
	if (!SimManager) SimManager = FindSimManager();
	if (!SimManager || SelectedUnitIds.Num() == 0) return;

	FVector HitPos;
	if (!RaycastGround(HitPos)) return;

	const int32 EnemyId = PickUnitNearWorld(HitPos, 1);
	if (EnemyId >= 0)
	{
		SimManager->IssueAttackTarget(SelectedUnitIds.Array(), EnemyId, 0);
	}
	else
	{
		SimManager->IssueMove(SelectedUnitIds.Array(), HitPos, 0);
		DrawDebugCircle(GetWorld(), HitPos + FVector(0, 0, 14), 85.f, 20, FColor(70, 255, 145), false, 0.35f, 0, 6.f, FVector(1, 0, 0), FVector(0, 1, 0), false);
	}
}

void AStarSimPlayerController::OnMidPressed()
{
	bIsMidPanning = true;
	GetMousePosition(MidPanLast.X, MidPanLast.Y);
}

void AStarSimPlayerController::OnMidReleased()
{
	bIsMidPanning = false;
}

void AStarSimPlayerController::OnArmAttackMove()
{
	if (SelectedUnitIds.Num() > 0) bAttackMoveArmed = true;
}

void AStarSimPlayerController::OnStopOrder()
{
	if (!SimManager) SimManager = FindSimManager();
	if (SimManager && SelectedUnitIds.Num() > 0) SimManager->IssueStop(SelectedUnitIds.Array(), 0);
}

void AStarSimPlayerController::OnHoldOrder()
{
	if (!SimManager) SimManager = FindSimManager();
	if (SimManager && SelectedUnitIds.Num() > 0) SimManager->IssueHold(SelectedUnitIds.Array(), 0);
}

void AStarSimPlayerController::OnTriggerAbility()
{
	FVector HitPos = FVector::ZeroVector;
	RaycastGround(HitPos);
	if (!SimManager) SimManager = FindSimManager();
	if (SimManager && SelectedUnitIds.Num() > 0) SimManager->IssueAbility(SelectedUnitIds.Array(), HitPos, 0);
}

void AStarSimPlayerController::OnToggleShowcase()
{
	FVector Focus(0.f, 0.f, 80.f);
	const uint32 Count = FStarSimNative::GetUnitsCount();
	const float* Data = FStarSimNative::GetUnitsPtr();
	const float Scale = SimManager ? SimManager->SimUnitsToCm : 100.f;
	if (Data && SelectedUnitIds.Num() > 0)
	{
		FVector Sum = FVector::ZeroVector;
		int32 Hits = 0;
		for (uint32 i = 0; i < Count; i++)
		{
			const int32 Off = i * FStarSimNative::UnitStride;
			if (SelectedUnitIds.Contains(FMath::RoundToInt(Data[Off])))
			{
				Sum += FVector(Data[Off + 3] * Scale, Data[Off + 4] * Scale, Data[Off + 5] * Scale);
				Hits++;
			}
		}
		if (Hits > 0) Focus = Sum / static_cast<float>(Hits);
	}
	if (AStarSimCameraPawn* CamPawn = Cast<AStarSimCameraPawn>(GetPawn()))
	{
		CamPawn->ToggleShowcaseAngle(Focus);
	}
}

void AStarSimPlayerController::OnRestartMatch()
{
	if (!SimManager) SimManager = FindSimManager();
	if (SimManager)
	{
		SimManager->RestartMatchup(SimManager->GetPlayerFaction(), SimManager->GetEnemyFaction(), 1337);
		SelectedUnitIds.Empty();
		SyncSelectionToManager();
	}
}

void AStarSimPlayerController::SetPlayerRace(int32 FactionId)
{
	if (!SimManager) SimManager = FindSimManager();
	if (SimManager)
	{
		SimManager->RestartMatchup(FactionId, SimManager->GetEnemyFaction(), 1337);
		SelectedUnitIds.Empty();
		SyncSelectionToManager();
	}
}

void AStarSimPlayerController::SetEnemyRace(int32 FactionId)
{
	if (!SimManager) SimManager = FindSimManager();
	if (SimManager)
	{
		SimManager->RestartMatchup(SimManager->GetPlayerFaction(), FactionId, 1337);
		SelectedUnitIds.Empty();
		SyncSelectionToManager();
	}
}

void AStarSimPlayerController::OnSelectAll()
{
	SelectedUnitIds.Empty();
	const uint32 Count = FStarSimNative::GetUnitsCount();
	const float* Data = FStarSimNative::GetUnitsPtr();
	if (Data)
	{
		for (uint32 i = 0; i < Count; i++)
		{
			const int32 Off = i * FStarSimNative::UnitStride;
			if (FMath::RoundToInt(Data[Off + 1]) == 0)
			{
				SelectedUnitIds.Add(FMath::RoundToInt(Data[Off]));
			}
		}
	}
	SyncSelectionToManager();
}

void AStarSimPlayerController::SyncSelectionToManager()
{
	if (!SimManager) SimManager = FindSimManager();
	if (SimManager) SimManager->SetSelectedUnits(SelectedUnitIds);
}

void AStarSimPlayerController::OnZoomIn()
{
	if (AStarSimCameraPawn* CamPawn = Cast<AStarSimCameraPawn>(GetPawn())) CamPawn->Zoom(-ZoomStep);
}

void AStarSimPlayerController::OnZoomOut()
{
	if (AStarSimCameraPawn* CamPawn = Cast<AStarSimCameraPawn>(GetPawn())) CamPawn->Zoom(ZoomStep);
}

int32 AStarSimPlayerController::PickUnitNearWorld(const FVector& WorldPos, int32 TeamFilter) const
{
	const float Scale = SimManager ? SimManager->SimUnitsToCm : 100.f;
	const float SimX = WorldPos.X / Scale;
	const float SimY = WorldPos.Y / Scale;

	const uint32 Count = FStarSimNative::GetUnitsCount();
	const float* Data = FStarSimNative::GetUnitsPtr();
	if (!Data) return -1;

	int32 BestId = -1;
	float BestDistSq = 1.6f;
	for (uint32 i = 0; i < Count; i++)
	{
		const int32 Off = i * FStarSimNative::UnitStride;
		if (FMath::RoundToInt(Data[Off + 1]) != TeamFilter) continue;
		const float DX = Data[Off + 3] - SimX;
		const float DY = Data[Off + 4] - SimY;
		const float D2 = DX * DX + DY * DY;
		if (D2 < BestDistSq)
		{
			BestDistSq = D2;
			BestId = FMath::RoundToInt(Data[Off]);
		}
	}
	return BestId;
}

bool AStarSimPlayerController::RaycastGround(FVector& OutWorld) const
{
	FVector WorldOrigin, WorldDir;
	if (!DeprojectMousePositionToWorld(WorldOrigin, WorldDir)) return false;

	FHitResult Hit;
	const FVector End = WorldOrigin + WorldDir * 25000.f;
	if (GetWorld()->LineTraceSingleByChannel(Hit, WorldOrigin, End, ECC_Visibility))
	{
		OutWorld = Hit.ImpactPoint;
		return true;
	}

	if (FMath::IsNearlyZero(WorldDir.Z)) return false;
	const float T = -WorldOrigin.Z / WorldDir.Z;
	if (T <= 0.f) return false;
	OutWorld = WorldOrigin + WorldDir * T;
	return true;
}

AStarSimManager* AStarSimPlayerController::FindSimManager() const
{
	for (TActorIterator<AStarSimManager> It(GetWorld()); It; ++It)
	{
		return *It;
	}
	return nullptr;
}
