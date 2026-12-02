export function collectObligations<T extends {key:string;reportId:number}>(fetchPage:(page:number)=>Promise<{rows:T[];more:boolean}>,signal?:AbortSignal,maxPages?:number):Promise<T[]>;
export function paginateObligations<T extends {key:string;reportId:number}>(rows:T[],page:number,size?:number):{rows:T[];more:boolean};
