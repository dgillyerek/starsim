#include "StarSimHUD.h"
#include "StarSimManager.h"
#include "StarSimNative.h"
#include "StarSimPlayerController.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "EngineUtils.h"

static FString FactionLabel(int32 F)
{
	switch (F)
	{
	case 0: return TEXT("Vanguard (Humans)");
	case 1: return TEXT("Axiom (AI Robots)");
	default: return TEXT("Xenovir (Aliens)");
	}
}

void AStarSimHUD::DrawHUD()
{
	Super::DrawHUD();
	if (!Canvas || !GEngine) return;

	AStarSimPlayerController* PC = Cast<AStarSimPlayerController>(GetOwningPlayerController());
	AStarSimManager* Mgr = nullptr;
	for (TActorIterator<AStarSimManager> It(GetWorld()); It; ++It)
	{
		Mgr = *It;
		break;
	}

	// 1. Marquee Selection Box
	if (PC && PC->bIsDraggingBox)
	{
		const float X0 = FMath::Min(PC->DragStartScreen.X, PC->DragCurrentScreen.X);
		const float Y0 = FMath::Min(PC->DragStartScreen.Y, PC->DragCurrentScreen.Y);
		const float W = FMath::Abs(PC->DragCurrentScreen.X - PC->DragStartScreen.X);
		const float H = FMath::Abs(PC->DragCurrentScreen.Y - PC->DragStartScreen.Y);
		if (W > 4.f || H > 4.f)
		{
			DrawRect(FLinearColor(0.24f, 1.0f, 0.55f, 0.14f), X0, Y0, W, H);
			DrawLine(X0, Y0, X0 + W, Y0, FLinearColor(0.3f, 1.0f, 0.58f, 0.95f), 1.5f);
			DrawLine(X0 + W, Y0, X0 + W, Y0 + H, FLinearColor(0.3f, 1.0f, 0.58f, 0.95f), 1.5f);
			DrawLine(X0 + W, Y0 + H, X0, Y0 + H, FLinearColor(0.3f, 1.0f, 0.58f, 0.95f), 1.5f);
			DrawLine(X0, Y0 + H, X0, Y0, FLinearColor(0.3f, 1.0f, 0.58f, 0.95f), 1.5f);
		}
	}

	// 2. Projected Unit HP / Shield Bars + Tactical Minimap Dots
	const float MapW = 200.f;
	const float MapH = 150.f;
	const float MapX = 16.f;
	const float MapY = Canvas->SizeY - MapH - 16.f;

	DrawRect(FLinearColor(0.04f, 0.06f, 0.10f, 0.85f), MapX, MapY, MapW, MapH);
	DrawRect(FLinearColor(0.10f, 0.14f, 0.22f, 0.70f), MapX, MapY, MapW * 0.23f, MapH);
	DrawRect(FLinearColor(0.10f, 0.14f, 0.22f, 0.70f), MapX + MapW * 0.77f, MapY, MapW * 0.23f, MapH);

	const uint32 UCount = FStarSimNative::GetUnitsCount();
	const float* UData = FStarSimNative::GetUnitsPtr();
	const float Scale = Mgr ? Mgr->SimUnitsToCm : 100.f;
	if (UData && PC)
	{
		for (uint32 i = 0; i < UCount; i++)
		{
			const int32 Off = i * FStarSimNative::UnitStride;
			const int32 Id = FMath::RoundToInt(UData[Off]);
			const int32 Team = FMath::RoundToInt(UData[Off + 1]);
			const float X = UData[Off + 3];
			const float Y = UData[Off + 4];
			const float Z = UData[Off + 5];
			const float HpR = UData[Off + 10];
			const float ShR = UData[Off + 11];
			const bool bSel = Mgr && Mgr->GetSelectedUnits().Contains(Id);

			// Minimap dot
			const float MX = MapX + ((X / 64.f) + 0.5f) * MapW;
			const float MY = MapY + ((Y / 48.f) + 0.5f) * MapH;
			const FLinearColor DotCol = Team == 0
				? (bSel ? FLinearColor(0.35f, 1.0f, 0.65f, 1.f) : FLinearColor(0.23f, 0.65f, 1.0f, 1.f))
				: FLinearColor(1.0f, 0.28f, 0.35f, 1.f);
			DrawRect(DotCol, MX - 2.f, MY - 2.f, 4.f, 4.f);

			if (bSel || HpR < 0.99f)
			{
				FVector2D Scr;
				if (PC->ProjectWorldLocationToScreen(FVector(X * Scale, Y * Scale, Z * Scale + 135.f), Scr))
				{
					const float BW = 30.f;
					DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.85f), Scr.X - BW * 0.5f, Scr.Y - 6.f, BW, 5.f);
					const FLinearColor HpCol = Team == 0 ? FLinearColor(0.25f, 0.96f, 0.55f, 1.f) : FLinearColor(1.0f, 0.3f, 0.36f, 1.f);
					DrawRect(HpCol, Scr.X - BW * 0.5f, Scr.Y - 5.f, BW * HpR, 3.f);
					if (ShR > 0.01f)
					{
						DrawRect(FLinearColor(0.28f, 0.90f, 1.0f, 1.f), Scr.X - BW * 0.5f, Scr.Y - 8.f, BW * ShR, 2.f);
					}
				}
			}
		}
	}

	// 3. Top Telemetry Banner
	const uint32* Stats = FStarSimNative::GetStatsPtr();
	UFont* Font = GEngine->GetSmallFont();
	DrawRect(FLinearColor(0.05f, 0.08f, 0.13f, 0.84f), 16.f, 14.f, Canvas->SizeX - 32.f, 34.f);
	if (Stats && Mgr)
	{
		const FString Line = FString::Printf(
			TEXT("STARSIM UE5.9 // %s vs %s  |  You: %u  Enemy: %u  Kills: %u  |  Tick %u  Hash 0x%08x%08x  %s"),
			*FactionLabel(Mgr->GetPlayerFaction()),
			*FactionLabel(Mgr->GetEnemyFaction()),
			Stats[1],
			Stats[2],
			Stats[3],
			Stats[0],
			Stats[6],
			Stats[5],
			(PC && PC->bAttackMoveArmed) ? TEXT("[ATTACK-MOVE ARMED]") : TEXT("")
		);
		DrawText(Line, FLinearColor(0.90f, 0.95f, 1.0f, 1.f), 28.f, 22.f, Font, 1.08f);
	}

	// 4. Bottom Controls Strip
	DrawText(
		TEXT("L-Drag: Box Select | R-Click: Move/Focus | A+LClick: Attack-Move | E: Ability | Q: Select All | Z: Close-Up | 1/2/3: Your Race | F1/F2/F3: Enemy Race | Space: Restart"),
		FLinearColor(0.68f, 0.78f, 0.92f, 0.95f),
		MapX + MapW + 18.f,
		Canvas->SizeY - 34.f,
		Font,
		1.0f
	);
}
