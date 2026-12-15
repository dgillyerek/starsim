#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "StarSimHUD.generated.h"

/**
 * Draws the SC2-style green marquee selection box, projected unit HP/shield bars,
 * Sector 09 tactical minimap, and telemetry/hotkey HUD inside UE5.
 */
UCLASS()
class STARSIM_API AStarSimHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;
};
