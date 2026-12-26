/* Rnote places its strokes with a general 4x4 matrix. GTK treats every such matrix as 3D, and its basic (cairo)
   drawing shows 3D parts as pink blocks. When the matrix is really flat, this passes it on as a 2D one.
   Everything is looked up when used, because Rnote's helper programs load this too and don't have GTK. */
#define _GNU_SOURCE
#include <dlfcn.h>

void *gsk_transform_matrix(void *next, const void *m)
{
	int (*to_2d)(const void *, double *, double *, double *, double *, double *, double *) = dlsym(RTLD_DEFAULT, "graphene_matrix_to_2d");
	void *(*flat)(void *, float, float, float, float, float, float) = dlsym(RTLD_DEFAULT, "gsk_transform_matrix_2d");
	void *(*real)(void *, const void *) = dlsym(RTLD_NEXT, "gsk_transform_matrix");
	double xx, yx, xy, yy, x0, y0;

	if (to_2d && flat && to_2d(m, &xx, &yx, &xy, &yy, &x0, &y0))
		return flat(next, xx, yx, xy, yy, x0, y0);
	return real(next, m);
}
