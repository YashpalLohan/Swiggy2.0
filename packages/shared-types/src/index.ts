export type Diet = "veg" | "nonveg" | "egg" | "jain";
export type MemberStatus = "invited" | "intent_submitted" | "proposed" | "paid";
export interface Gate { id: string; name: string; lat: number; lng: number }
export interface Campus { id: string; name: string; gates: Gate[] }
export interface Intent { cuisines: string[]; diet: Diet; maxPrice: number; spice: "mild" | "medium" | "hot"; avoid: string[]; mustHave: string[]; mood: string }
export interface Member { id: string; name: string; upiHandle: string; diet: Diet; intentText: string; parsedIntent: Intent; status: MemberStatus }
export interface Squad { id: string; name: string; campusId: string; gateId: string; captainId: string; budgetPerHead: number; windowMinutes: number; members: Member[] }
export interface MenuItem { id: string; name: string; description: string; price: number; diet: Diet; tags: string[] }
export interface Restaurant { id: string; name: string; cuisines: string[]; rating: number; etaMinutes: number; priceForTwo: number; distanceKm: number; menu: MenuItem[] }
export interface MCPCall { id: string; server: "food" | "instamart" | "dineout"; tool: string; latencyMs: number; ok: boolean; timestamp: string; error?: string }
export interface SeedData { campus: Campus; squad: Squad; restaurants: Restaurant[]; mcpCalls: MCPCall[] }
export type AnalyticsEventName = "squad_created" | "intent_submitted" | "proposal_viewed" | "pool_joined" | "pool_locked" | "payment_collected" | "checkout_confirmed" | "order_delivered" | "table_booked";
export interface AnalyticsEvent { event: AnalyticsEventName; properties: Record<string, string | number | boolean>; }
