import { NextResponse } from "next/server";
import { randomUUID } from "crypto";
import { requireAdmin } from "../../../../lib/authz";
import { PMGC_GREEN_TEAMS } from "../../../../lib/pmgc-green";
import { PMGC_RED_TEAMS } from "../../../../lib/pmgc-red";
import { PMGC_GRAND_FINALS_DAY1 } from "../../../../lib/pmgc-grand-finals-day1";

export async function POST(request: Request) {
  const { supabase, user, isAdmin } = await requireAdmin(); if (!user || !isAdmin) return NextResponse.json({ error: "Admin access required" }, { status: 403 });
  const body = await request.json(); const { data: state } = await supabase.from("app_state").select("payload").eq("id", "default").single(); const payload = state?.payload || { tournaments: [] };
  if (body.template === "pmgc-green") {
    const master = payload.tournaments.find((item: any) => item.name === "PUBG Mobile Global Championship 2026"); if (!master) return NextResponse.json({ error: "PMGC 2026 master tournament not found" }, { status: 404 });
    const players = Object.entries(PMGC_GREEN_TEAMS).flatMap(([team, names]) => names.map((player, index) => ({ id: `${team}::${player}`, player, esports_team: team, period: "PMGC 2026", rank: index + 1, elims: 0, points: 0 })));
    const event = { id: randomUUID(), name: "Group Stage - Green", status: "open", master_id: master.id, round_name: "Group Stage - Green", period: "PMGC 2026", players, stats: [], stats_imported: false, include_assist_points: true, include_contribution_points: true };
    payload.tournaments = [...(payload.tournaments || []), event]; master.round_ids = [...(master.round_ids || []), event.id];
    const { error } = await supabase.from("app_state").update({ payload, updated_at: new Date().toISOString() }).eq("id", "default"); if (error) return NextResponse.json({ error: error.message }, { status: 400 }); return NextResponse.json({ event, playerCount: players.length });
  }
  if (body.template === "pmgc-red") {
    const master = payload.tournaments.find((item: any) => item.name === "PUBG Mobile Global Championship 2026"); if (!master) return NextResponse.json({ error: "PMGC 2026 master tournament not found" }, { status: 404 });
    const players = Object.entries(PMGC_RED_TEAMS).flatMap(([team,names]) => names.map((player,index) => ({id:`${team}::${player}`,player,esports_team:team,period:"PMGC 2026",rank:index+1,elims:0,points:0})));
    const event = {id:randomUUID(),name:"Group Stage - Red",status:"open",master_id:master.id,round_name:"Group Stage - Red",period:"PMGC 2026",players,stats:[],stats_imported:false,include_assist_points:true,include_contribution_points:true}; payload.tournaments=[...(payload.tournaments||[]),event]; master.round_ids=[...(master.round_ids||[]),event.id]; const {error}=await supabase.from("app_state").update({payload,updated_at:new Date().toISOString()}).eq("id","default"); if(error)return NextResponse.json({error:error.message},{status:400}); return NextResponse.json({event,playerCount:players.length});
  }
  if (body.template === "pmgc-grand-finals-day1") {
    const master = payload.tournaments.find((item: any) => item.name === "PUBG Mobile Global Championship 2026"); if (!master) return NextResponse.json({ error: "PMGC 2026 master tournament not found" }, { status: 404 });
    const players=Object.entries(PMGC_GRAND_FINALS_DAY1).flatMap(([team,names])=>(names as string[]).map((player,index)=>({id:`${team}::${player}`,player,esports_team:team,period:"PMGC 2026",rank:index+1,elims:0,points:0}))); const event={id:randomUUID(),name:"PMGC Grand Finals Day 1",status:"open",master_id:master.id,round_name:"PMGC Grand Finals Day 1",period:"PMGC 2026",players,stats:[],stats_imported:false,include_assist_points:true,include_contribution_points:true}; payload.tournaments=[...(payload.tournaments||[]),event];master.round_ids=[...(master.round_ids||[]),event.id];const{error}=await supabase.from("app_state").update({payload,updated_at:new Date().toISOString()}).eq("id","default");if(error)return NextResponse.json({error:error.message},{status:400});return NextResponse.json({event,playerCount:players.length});
  }
  if (!body.name) return NextResponse.json({ error: "Tournament name is required" }, { status: 400 });
  const eventName=String(body.name).trim(); const isRed=eventName.toLowerCase()==="group stage - red"; const isGreen=eventName.toLowerCase()==="group stage - green"; const isGrandFinals=eventName.toLowerCase()==="cegc grand finals"; const isDay1=eventName.toLowerCase()==="pmgc grand finals day 1"; const templateTeams=isRed?PMGC_RED_TEAMS:isGreen?PMGC_GREEN_TEAMS:isDay1?PMGC_GRAND_FINALS_DAY1:null; const players=templateTeams?Object.entries(templateTeams).flatMap(([team,names])=>(names as string[]).map((player,index)=>({id:`${team}::${player}`,player,esports_team:team,period:"PMGC 2026",rank:index+1,elims:0,points:0}))):[];
  if(isGrandFinals&&body.master_id){payload.tournaments.filter((item:any)=>item.master_id===body.master_id).forEach((item:any)=>{item.status="completed";});}
  const event = { id: randomUUID(), name: eventName, status: templateTeams?"open":(body.status || "upcoming"), is_master: Boolean(body.is_master), master_id: body.master_id || null, players, stats: [], stats_imported: false, include_assist_points: templateTeams?true:Boolean(body.include_assist_points), include_contribution_points: body.include_contribution_points !== false };
  payload.tournaments = [...(payload.tournaments || []), event]; const { error } = await supabase.from("app_state").update({ payload, updated_at: new Date().toISOString() }).eq("id", "default"); if (error) return NextResponse.json({ error: error.message }, { status: 400 }); return NextResponse.json({ event });
}
