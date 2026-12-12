const now = new Date();
export default { year: now.getFullYear(), time: now.toISOString(), v: now.getTime().toString(36) };
