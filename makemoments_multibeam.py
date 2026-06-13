# run inside CASA 

# USAGE: 
# makemoms(filename,channel_range,Npix)
# Here channel_range is the channel range to make moment maps
# Npix is the number of connected voxels, below which the structure will be flagged 
# Example:: 
# execfile('makemoments.py') 
# makemoms('cube_CO65_contsub_selfcal_image.fits','485~510',10)

import os
import glob
import numpy as np
from astropy.io import fits
from matplotlib import pyplot as plt
from scipy		import ndimage
from astropy.utils.console import ProgressBar


def flagdwarfs(filename,Npix):

	filename = filename 
	cube	 = fits.open(filename)
	header	 = cube[0].header
	if len(cube[0].data.shape) ==4:
		sig = cube[0].data[0,:]
		mask= cube[0].data [0,:]> 0 # * noise[0].data
	else:
		sig = cube[0].data
		mask= cube[0].data > 0 # * noise[0].data

   
	# This is to find connected components in an array
	# https://scipy-lectures.org/intro/scipy/auto_examples/plot_connect_measurements.html
	# by default, it is 2-D array. However, I found this to adopt to 3-D cubes
	# https://stackoverflow.com/questions/36917944/label-3d-numpy-array-with-scipy-ndimage-label

	# Define the 3-D connectivity structure used by ndimage.label.
	# Only voxels sharing a face are treated as connected.
	# This structure can be modified if a different connectivity criterion is desired.
	str_3D = np.array([[[0, 0, 0],
						[0, 1, 0],
						[0, 0, 0]],
					  [[0, 1, 0],
						[1, 1, 1],
						[0, 1, 0]],
					  [[0, 0, 0],
						[0, 1, 0],
						[0, 0, 0]]],
					  dtype='uint8')
	
	labels, nb = ndimage.label(mask, structure=str_3D)
	slices = ndimage.find_objects(labels)
	
	print("=========================================================================")
	print("|Eliminating 3-D structures with less than Npix connected voxels (in 3-D).|")
	print("=========================================================================")
	

	with ProgressBar(nb) as bar:
		for i in range(1, nb + 1):
			bar.update()
			# current region
			current_slice = slices[i-1]
			if current_slice is None:
				continue
			
			label_region = labels[current_slice]
			actual_size = np.count_nonzero(label_region == i)

			if actual_size < Npix:
				sig_region = sig[current_slice]
				sig_region[label_region == i] = np.nan
			
	
	hdu = fits.PrimaryHDU(header=header,data=sig)
	hdu.writeto('flagged.fits',overwrite=True)





def makemoms(fitsfilename,chans,Npix): 
	imgname		= fitsfilename[0:-4]+"image"
	outputname	= fitsfilename[0:-5]+"_mom0.fits"
	outputname1 = fitsfilename[0:-5]+"_mom1.fits"
	outputname2 = fitsfilename[0:-5]+"_mom2.fits"
	# -- import fits file without primary beam (PB) correction 

	#	 This is because the noise+signal is uniform in this data. 
	importfits(imagename=imgname,fitsimage=fitsfilename,overwrite=True)

	# -- names of the images 
	sm_img	  = 'sm.image'
	sm_sm_img = 'sm_sm.image'

	# -- read header 
	myhead	  = imhead(imgname,mode  = 'list')


	if	len(myhead['shape']) == 4:
		if	myhead['shape'][2] <= 2:
			axis	  = 3
			channels  =  myhead['shape'][3] 
		else:
			channels  =  myhead['shape'][2] 
			axis	  = 2
	elif len(myhead['shape']) == 3:
		channels  =  myhead['shape'][2] 
		axis		  = 2

	perbmaj =  np.arange(channels)*1.0
	perbmin =  np.arange(channels)*1.0
	perbpa	=  np.arange(channels)*1.0
	
	if 'perplanebeams' in myhead:
		print('multiple beams per channel? -- yes')
		for i in range(0, channels):
			print(i)
			perbmaj[i] = myhead['perplanebeams']['*'+str(i)]['major']['value']
			perbmin[i] = myhead['perplanebeams']['*'+str(i)]['minor']['value']
			perbpa[i]  = myhead['perplanebeams']['*'+str(i)]['positionangle']['value']
	
		bmaj = np.nanmean(perbmaj)
		bmin = np.nanmean(perbmin)
	
	else:
		print('multiple beams per channel? -- no')
		bmaj = myhead['beammajor']['value']
		bmin = myhead['beamminor']['value']
	
#	 myhead    = imhead(imgname,mode  = 'list')
#	 bmaj	   = myhead['beammajor']['value']
#	 bmin	   = myhead['beamminor']['value']
 
	# -- define the aimed angular resolution after convolution. It is 1.5 x of the mean original value. 1.5^2 ~ 2.25 x area   
	out_Beam = str(1.5 * max(np.mean(bmaj),np.mean(bmin)))+"arcsec"

	# -- convolve to 1.5 x angular resolution 
	imsmooth(imagename=imgname, outfile=sm_img, kernel='gauss', major=out_Beam, minor=out_Beam, pa="0deg",targetres=True,overwrite=True)

	# -- convolve to 2 x channel width,  2.25 x 2 ~ 4.5 x smoothing 
	specsmooth(imagename=sm_img, outfile=sm_sm_img,  axis=axis, dmethod="",width=2,function='hanning',overwrite=True)

	# -- define cutoff to be 3.5 sigma from the convolved datacube	
	#  This can be tuned, for optimising the final moment-0 map. 
	up_cutoff = 3.5 * imstat(sm_sm_img)['rms'][0]

	# --  make mask using up_cutoff on the smoothed, non-PB corrected datacube,  and apply the mask to the original, unmasked, PB corrected datacube.
	os.system("rm -rf mask*")
	ia.open(imgname)
	ia.calcmask(mask=str(sm_sm_img)+" > "+str(up_cutoff),name='masked_img')
	ia.close()
	
	os.system('rm -rf file_w_dwarfs.fits flagged.fits img_wo_dwarfs.im') 
	exportfits(imagename=imgname,fitsimage='file_w_dwarfs.fits')
	flagdwarfs('file_w_dwarfs.fits',Npix)
	importfits(fitsimage='flagged.fits',imagename='img_wo_dwarfs.im')
	imgname = 'img_wo_dwarfs.im'
	exportfits(imagename=imgname,fitsimage='file_wo_dwarfs.fits',overwrite=True)


	# -- Make moment0 image, using the masked, original resolution, PB-corrected datacube. 
	os.system("rm -rf image.mom0 mom0.fits")
	outputname ='mom0.fits'
	immoments( imagename=imgname,moments=0,chans=chans,outfile='image.mom0') 
	exportfits(imagename='image.mom0',fitsimage=outputname,overwrite=True)

	os.system("rm -rf image.mom1 mom1.fits")
	outputname ='mom1.fits'
	immoments( imagename=imgname,moments=1,chans=chans,outfile='image.mom1',excludepix=[-100.,0.0]) 
	exportfits(imagename='image.mom1',fitsimage=outputname,overwrite=True)

	os.system("rm -rf image.mom2 mom2.fits")
	outputname ='mom2.fits'
	immoments( imagename=imgname,moments=2,chans=chans,outfile='image.mom2',excludepix=[-100.,0.0]) 
	exportfits(imagename='image.mom2',fitsimage=outputname,overwrite=True)
	
	  
