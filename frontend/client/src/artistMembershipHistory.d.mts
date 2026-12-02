export function collectHistoryPages<T extends {key:string;time:string}>(fetchPage:(page:number)=>Promise<{rows:T[];more:boolean}>,signal?:AbortSignal,maxPages?:number):Promise<T[]>;
export function paginateHistory<T extends {key:string;time:string}>(rows:T[],page:number,size?:number):{rows:T[];more:boolean};
