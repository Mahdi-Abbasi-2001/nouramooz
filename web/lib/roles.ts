/** Where each kind of user lands after signing in. */
export const home = (me: { is_admin: boolean; is_teacher: boolean }) => (me.is_admin ? "/admin" : me.is_teacher ? "/teacher" : "/dashboard");
