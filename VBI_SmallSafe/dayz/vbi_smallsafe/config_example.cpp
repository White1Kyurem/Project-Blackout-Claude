// Model-related config entries for VBI_SmallSafe.
// Void's Base Items already defines VBI_SmallSafe (and its _Kit); merge these entries
// into that class instead of adding a second definition. Base class, cargo size and
// weight are only suggestions.
class CfgPatches
{
	class VBI_SmallSafe_Model
	{
		units[] = {};
		weapons[] = {};
		requiredVersion = 0.1;
		requiredAddons[] = {"DZ_Data"};
	};
};
class CfgVehicles
{
	class Container_Base;
	class VBI_SmallSafe: Container_Base
	{
		scope = 2;
		displayName = "Small Safe";
		descriptionShort = "Small powder-coated steel safe with keypad.";
		model = "vbi_smallsafe\vbi_smallsafe.p3d";
		hiddenSelections[] = {"camo"};
		hiddenSelectionsTextures[] = {"vbi_smallsafe\data\vbi_smallsafe_co.paa"};
		hiddenSelectionsMaterials[] = {"vbi_smallsafe\data\vbi_smallsafe.rvmat"};
		weight = 35000;
		itemSize[] = {5,5};
		itemsCargoSize[] = {6,5};
		physLayer = "item_large";
		carveNavmesh = 1;
		heavyItem = 1;
		class AnimationSources
		{
			class door
			{
				source = "user";
				animPeriod = 0.9;
				initPhase = 0;
			};
			class handle
			{
				source = "user";
				animPeriod = 0.3;
				initPhase = 0;
			};
		};
		class DamageSystem
		{
			class GlobalHealth
			{
				class Health
				{
					hitpoints = 1000;
					healthLevels[] =
					{
						{1.0,{"vbi_smallsafe\data\vbi_smallsafe.rvmat"}},
						{0.7,{"vbi_smallsafe\data\vbi_smallsafe.rvmat"}},
						{0.5,{"vbi_smallsafe\data\vbi_smallsafe_damage.rvmat"}},
						{0.3,{"vbi_smallsafe\data\vbi_smallsafe_damage.rvmat"}},
						{0.0,{"vbi_smallsafe\data\vbi_smallsafe_destruct.rvmat"}}
					};
				};
			};
		};
	};
};
